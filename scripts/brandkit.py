#!/usr/bin/env python3
"""brand-kit-builder: monta um manual de marca a partir de um único arquivo de logo.

Uso:
  python3 brandkit.py iniciar <logo.svg|png|jpg> --nome "Marca" --saida <pasta>
                     [--primaria "#hex"] [--secundaria "#hex"] [--fundo auto|conectado|manter]
      Analisa o logo (tira o fundo sólido de PNG/JPG), extrai as cores, gera as versões
      (negativa e uma cor) e escreve <pasta>/brand.json com o status de cada item.

  python3 brandkit.py fonte "Nome da Fonte"
      Confere se a família existe no Google Fonts e quais pesos tem.

  python3 brandkit.py montar <pasta> [--sem-pdf]
      Lê <pasta>/brand.json e gera manual-de-marca.html (13 páginas A4 deitadas,
      com botão Exportar PDF) e manual-de-marca.pdf (se houver Chrome ou Edge).

Status de cada item no brand.json:
  identificado  veio do logo ou da pessoa, sem dúvida
  sugerido      proposto; precisa da aprovação da pessoa
  pendente      falta informação: aparece como caixa "A definir" no manual
  atencao       inconsistência ou problema encontrado (lista de revisão)

SVG funciona só com a biblioteca padrão. PNG/JPG precisam do Pillow e, para tirar o
fundo, do numpy (pip install pillow numpy). Parte da skill brand-kit-builder, de Cristiano Zannini (MIT).
"""
import argparse
import base64
import datetime
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import warnings
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cores  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))

NOMES_CSS = {
    "black": "#000000", "white": "#FFFFFF", "red": "#FF0000", "green": "#008000",
    "blue": "#0000FF", "yellow": "#FFFF00", "orange": "#FFA500", "purple": "#800080",
    "gray": "#808080", "grey": "#808080", "navy": "#000080", "teal": "#008080",
    "maroon": "#800000", "olive": "#808000", "silver": "#C0C0C0", "lime": "#00FF00",
    "aqua": "#00FFFF", "fuchsia": "#FF00FF",
}
IGNORAR = {"none", "transparent", "currentcolor", "inherit", "context-fill", "context-stroke"}
SHAPES = r"<(path|rect|circle|ellipse|polygon|polyline|text|line)\b"


def item(valor, status, nota=""):
    return {"valor": valor, "status": status, "nota": nota}


# ------------------------------------------------------------------ leitura de cor


def normalizar_cor(valor):
    v = valor.strip().lower()
    if not v or v in IGNORAR or v.startswith("url("):
        return None
    if v.startswith("#"):
        h = v[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) == 8:
            h = h[:6]
        if re.fullmatch(r"[0-9a-f]{6}", h):
            return "#" + h.upper()
        return None
    m = re.fullmatch(r"rgba?\(\s*([\d.]+)%?\s*[, ]\s*([\d.]+)%?\s*[, ]\s*([\d.]+)%?.*\)", v)
    if m:
        vals = [float(x) for x in m.groups()]
        if "%" in v:
            vals = [x * 2.55 for x in vals]
        return cores.rgb_to_hex(vals)
    return NOMES_CSS.get(v)


def cores_do_svg(texto):
    """Conta as cores declaradas no SVG (atributos, style e <style>)."""
    achadas = []
    for attr in ("fill", "stroke", "stop-color"):
        for m in re.finditer(r'\b' + attr + r'\s*=\s*"([^"]*)"', texto):
            achadas.append(m.group(1))
        for m in re.finditer(attr + r'\s*:\s*([^;"}]+)', texto):
            achadas.append(m.group(1))
    contagem = Counter()
    for a in achadas:
        c = normalizar_cor(a)
        if c:
            contagem[c] += 1
    # Formas sem fill herdam preto, a não ser que um grupo ou o <svg> defina fill.
    tem_fill_herdado = re.search(r"<(svg|g)\b[^>]*\bfill\s*=", texto) or re.search(
        r"(svg|g)\s*\{[^}]*fill", texto)
    if not tem_fill_herdado:
        for m in re.finditer(SHAPES + r"[^>]*>", texto):
            tag = m.group(0)
            if "fill" not in tag and "class=" not in tag and "stroke" not in tag:
                contagem["#000000"] += 1
    return contagem


def info_svg(texto):
    vb = re.search(r'viewBox\s*=\s*"([^"]+)"', texto)
    w = h = None
    if vb:
        partes = [float(x) for x in re.split(r"[ ,]+", vb.group(1).strip())]
        if len(partes) == 4:
            w, h = partes[2], partes[3]
    if w is None:
        mw = re.search(r'<svg[^>]*\bwidth\s*=\s*"([\d.]+)', texto)
        mh = re.search(r'<svg[^>]*\bheight\s*=\s*"([\d.]+)', texto)
        if mw and mh:
            w, h = float(mw.group(1)), float(mh.group(1))
    fontes = sorted(set(m.group(1).split(",")[0].strip().strip("'\"") for m in re.finditer(
        r'font-family\s*[=:]\s*"?([^";>]+)', texto)))
    return {
        "largura": w, "altura": h,
        "tem_texto": bool(re.search(r"<text\b", texto)),
        "fontes": fontes,
        "tem_imagem_embutida": bool(re.search(r"<image\b", texto)),
        "tem_gradiente": bool(re.search(r"<(linearGradient|radialGradient)\b", texto)),
    }


def rasterizar_svg(caminho, tamanho=600):
    """Tenta gerar um PNG do SVG (cairosvg ou, no Mac, qlmanage). Devolve caminho ou None."""
    destino = tempfile.mkdtemp()
    try:
        import cairosvg  # type: ignore
        saida = os.path.join(destino, "logo.png")
        cairosvg.svg2png(url=caminho, write_to=saida, output_width=tamanho)
        return saida
    except Exception:
        pass
    if shutil.which("qlmanage"):
        try:
            subprocess.run(["qlmanage", "-t", "-s", str(tamanho), "-o", destino, caminho],
                           capture_output=True, timeout=30)
            for f in os.listdir(destino):
                if f.endswith(".png"):
                    return os.path.join(destino, f)
        except Exception:
            pass
    return None


def cores_do_raster(caminho):
    """Cores dominantes de um PNG/JPG, ignorando fundo e transparência. Precisa do Pillow."""
    try:
        from PIL import Image
    except ImportError:
        sys.exit("Para logos PNG/JPG instale o Pillow:  pip install pillow")
    img = Image.open(caminho)
    info = {"largura": img.width, "altura": img.height, "modo": img.mode}
    img = img.convert("RGBA")
    img.thumbnail((320, 320))
    pix = list(img.getdata())
    tem_alpha = any(p[3] < 250 for p in pix)
    info["transparente"] = tem_alpha
    fundo = None
    if not tem_alpha:
        w, h = img.size
        cantos = [img.getpixel((0, 0)), img.getpixel((w - 1, 0)),
                  img.getpixel((0, h - 1)), img.getpixel((w - 1, h - 1))]
        fundo = Counter(c[:3] for c in cantos).most_common(1)[0][0]
        info["fundo"] = cores.rgb_to_hex(fundo)

    def perto_do_fundo(c):
        return fundo is not None and sum(abs(a - b) for a, b in zip(c, fundo)) < 40

    validos = [p[:3] for p in pix if p[3] >= 200 and not perto_do_fundo(p[:3])]
    if not validos:
        return Counter(), info
    linha = Image.new("RGB", (len(validos), 1))
    linha.putdata(validos)
    q = linha.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    indices = list(q.getdata())
    grupos = {}
    for idx, cor in zip(indices, validos):
        grupos.setdefault(idx, Counter())[cor] += 1
    total = len(validos)
    reps = []
    for idx, cont in grupos.items():
        exata = cont.most_common(1)[0][0]
        reps.append([cores.rgb_to_hex(exata), sum(cont.values())])
    # junta grupos quase iguais (bordas suavizadas)
    reps.sort(key=lambda r: -r[1])
    finais = []
    for hx, n in reps:
        for f in finais:
            if distancia(hx, f[0]) < 0.08:
                f[1] += n
                break
        else:
            finais.append([hx, n])
    contagem = Counter()
    for hx, n in finais:
        if n / total >= 0.03:
            contagem[hx] = n
    return contagem, info


def distancia(h1, h2):
    """Distância em OKLab (perceptual). ~0.02 = quase indistinguível."""
    a, b = cores.hex_to_oklch(h1), cores.hex_to_oklch(h2)

    def lab(c):
        L, C, H = c
        return (L, C * math.cos(math.radians(H)), C * math.sin(math.radians(H)))
    return math.dist(lab(a), lab(b))


# ------------------------------------------------------------------ versões do logo


def recolorir_svg(texto, cor):
    def troca(m):
        v = m.group(2)
        if normalizar_cor(v) is None and v.strip().lower() not in NOMES_CSS:
            return m.group(0)
        return m.group(1) + cor + m.group(3)
    t = re.sub(r'(\b(?:fill|stroke|stop-color)\s*=\s*")([^"]*)(")', troca, texto)
    t = re.sub(r'((?:fill|stroke|stop-color)\s*:\s*)([^;"}]+)()', troca, t)
    # formas sem fill herdam do <svg>
    t = re.sub(r"<svg\b", f'<svg fill="{cor}"', t, count=1) if not re.search(
        r"<svg\b[^>]*\bfill\s*=", t) else t
    return t


def recolorir_png(origem, destino, cor):
    from PIL import Image
    img = Image.open(origem).convert("RGBA")
    r, g, b = cores.hex_to_rgb(cor)
    alpha = img.getchannel("A")
    nova = Image.new("RGBA", img.size, (r, g, b, 255))
    nova.putalpha(alpha)
    nova.save(destino)


# ------------------------------------------------------------------ remoção de fundo


def _mapa_de_fundo(arr, borda=6, bloco=40):
    """Cor de fundo por pixel (aceita fundo com leve degradê). arr: HxWx3 float."""
    import numpy as np
    from PIL import Image
    h, w, _ = arr.shape
    amostra = np.concatenate([arr[:borda].reshape(-1, 3), arr[-borda:].reshape(-1, 3),
                              arr[:, :borda].reshape(-1, 3), arr[:, -borda:].reshape(-1, 3)])
    base = np.median(amostra, axis=0)
    perto = np.sqrt(((arr - base) ** 2).sum(axis=2)) < 40
    gh, gw = max(1, h // bloco), max(1, w // bloco)
    grade = np.full((gh, gw, 3), np.nan)
    for i in range(gh):
        for j in range(gw):
            y0, y1 = i * h // gh, (i + 1) * h // gh
            x0, x1 = j * w // gw, (j + 1) * w // gw
            m = perto[y0:y1, x0:x1]
            if m.mean() > 0.2:
                grade[i, j] = np.median(arr[y0:y1, x0:x1][m], axis=0)
    # preenche blocos sem fundo visível com a média dos vizinhos
    for _ in range(max(gh, gw)):
        falta = np.isnan(grade[..., 0])
        if not falta.any():
            break
        p = np.pad(grade, ((1, 1), (1, 1), (0, 0)), constant_values=np.nan)
        viz = np.stack([p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]])
        with np.errstate(all="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            media = np.nanmean(viz, axis=0)
        grade[falta] = media[falta]
    grade[np.isnan(grade)] = np.broadcast_to(base, grade.shape)[np.isnan(grade)]
    img = Image.fromarray(np.clip(grade, 0, 255).astype("uint8")).resize((w, h), Image.BILINEAR)
    return np.asarray(img).astype(float), base


def _conectado_a_borda(mascara):
    """Marca os pixels de fundo ligados à borda (busca numa versão reduzida)."""
    import numpy as np
    from collections import deque
    from PIL import Image
    h, w = mascara.shape
    esc = min(1.0, 600 / max(h, w))
    sh, sw = max(1, int(h * esc)), max(1, int(w * esc))
    peq = np.asarray(Image.fromarray(mascara.astype("uint8") * 255).resize((sw, sh), Image.NEAREST)) > 127
    vis = np.zeros_like(peq)
    fila = deque()
    for y in range(sh):
        for x in (0, sw - 1):
            if peq[y, x] and not vis[y, x]:
                vis[y, x] = True
                fila.append((y, x))
    for x in range(sw):
        for y in (0, sh - 1):
            if peq[y, x] and not vis[y, x]:
                vis[y, x] = True
                fila.append((y, x))
    while fila:
        y, x = fila.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < sh and 0 <= nx < sw and peq[ny, nx] and not vis[ny, nx]:
                vis[ny, nx] = True
                fila.append((ny, nx))
    # amplia e engorda 2px para pegar a borda suavizada
    grande = Image.fromarray(vis.astype("uint8") * 255).resize((w, h), Image.NEAREST)
    from PIL import ImageFilter
    grande = grande.filter(ImageFilter.MaxFilter(5))
    return np.asarray(grande) > 127


def remover_fundo(origem, destino, modo="auto", t0=10.0, t1=48.0):
    """Tira o fundo sólido de um PNG/JPG. modo 'auto' tira toda cor igual ao fundo (inclusive o
    miolo de letras); 'conectado' só tira o fundo ligado à borda (preserva detalhes da cor do
    fundo dentro do logo). Devolve (ok, mensagem)."""
    try:
        import numpy as np
    except ImportError:
        return False, "Para tirar o fundo instale o numpy:  python3 -m pip install --user numpy"
    from PIL import Image
    img = Image.open(origem).convert("RGB")
    arr = np.asarray(img).astype(float)
    fundo, base = _mapa_de_fundo(arr)
    d = np.sqrt(((arr - fundo) ** 2).sum(axis=2))
    alpha = np.clip((d - t0) / (t1 - t0), 0, 1)
    if modo == "conectado":
        ligado = _conectado_a_borda(d < t1)
        alpha = np.where(ligado, alpha, 1.0)
    # tira a mistura com o fundo das bordas suavizadas
    a = alpha[..., None]
    cor = np.where(a > 0.01, (arr - (1 - a) * fundo) / np.maximum(a, 0.01), 0)
    rgba = np.dstack([np.clip(cor, 0, 255), alpha * 255]).astype("uint8")
    out = Image.fromarray(rgba)
    caixa = out.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    if not caixa:
        return False, "Não sobrou nada depois de tirar o fundo."
    x0, y0, x1, y1 = caixa
    m = int(0.03 * max(x1 - x0, y1 - y0))
    out = out.crop((max(0, x0 - m), max(0, y0 - m), min(out.width, x1 + m), min(out.height, y1 + m)))
    out.save(destino)
    return True, cores.rgb_to_hex(base)


# ------------------------------------------------------------------ iniciar

TINTA = "#1A1A1A"


def escolher_cores(contagem, primaria=None, secundaria=None):
    total = sum(contagem.values()) or 1
    lista = []
    for hx, n in contagem.most_common():
        L, C, H = cores.hex_to_oklch(hx)
        lista.append({"hex": hx, "participacao": round(n / total, 3),
                      "neutra": C < 0.03, "nome": cores.hue_name(H, C, L)})
    coloridas = [c for c in lista if not c["neutra"]]
    if primaria:
        prim = primaria.upper()
    elif coloridas:
        prim = coloridas[0]["hex"]
    elif lista:
        prim = min(lista, key=lambda c: cores.hex_to_oklch(c["hex"])[0])["hex"]
    else:
        prim = TINTA
    sec = secundaria.upper() if secundaria else None
    if not sec:
        ph = cores.hex_to_oklch(prim)[2]
        for c in coloridas:
            if c["hex"] != prim and cores.hue_distance(cores.hex_to_oklch(c["hex"])[2], ph) > 30:
                sec = c["hex"]
                break
    return lista, prim, sec


def nome_cor(hx, papel=""):
    L, C, H = cores.hex_to_oklch(hx)
    n = cores.hue_name(H, C, L)
    n = n[0].upper() + n[1:]
    return f"{n} {papel}".strip()


def iniciar(args):
    logo = os.path.abspath(args.logo)
    if not os.path.exists(logo):
        sys.exit(f"Arquivo não encontrado: {logo}")
    ext = os.path.splitext(logo)[1].lower().lstrip(".")
    if ext not in ("svg", "png", "jpg", "jpeg", "webp"):
        sys.exit("Formato não suportado. Use SVG, PNG, JPG ou WEBP. (PDF/AI/EPS: exporte para SVG.)")
    saida = os.path.abspath(args.saida)
    assets = os.path.join(saida, "assets")
    os.makedirs(assets, exist_ok=True)
    original = os.path.join(assets, f"logo-original.{ext}")
    shutil.copyfile(logo, original)

    pend = []  # (seção, item, tipo, descrição, como resolver)
    formato_enviado = ext.upper()
    info = {}
    if ext == "svg":
        texto = open(logo, encoding="utf-8", errors="replace").read()
        info = info_svg(texto)
        contagem = cores_do_svg(texto)
        declaradas = list(contagem)
        png = rasterizar_svg(logo)
        if png:
            area, _ = cores_do_raster(png)
            exatas = list(contagem)
            if exatas and area:
                pesada = Counter()
                for hx, n in area.items():
                    alvo = min(exatas, key=lambda e: distancia(e, hx))
                    if distancia(alvo, hx) < 0.08:
                        pesada[alvo] += n
                if pesada:
                    contagem = pesada
        if info.get("tem_imagem_embutida"):
            pend.append(("Logo", "SVG com imagem embutida", "atencao",
                         "O SVG contém uma imagem bitmap dentro: não é um vetor de verdade.",
                         "Peça o arquivo vetorial original."))
        transparente = True
    else:
        contagem, info = cores_do_raster(logo)
        transparente = info.get("transparente", False)
        if not transparente and args.fundo != "manter":
            sem_fundo = os.path.join(assets, "logo-original.png")
            enviado = os.path.join(assets, f"logo-enviado.{ext}")
            os.replace(original, enviado)
            ok, msg = remover_fundo(enviado, sem_fundo, args.fundo)
            if ok:
                logo, original, ext = sem_fundo, sem_fundo, "png"
                contagem, info = cores_do_raster(logo)
                transparente = True
                pend.append(("Logo", "Fundo removido automaticamente", "atencao",
                             f"O arquivo enviado tinha fundo sólido ({msg}). O fundo foi retirado "
                             "por cor (modo " + args.fundo + "): bordas podem ficar levemente "
                             "serrilhadas e partes da logo da mesma cor do fundo podem ter sumido.",
                             "Confira as versões sobre fundo escuro. O ideal continua sendo o vetor "
                             "ou um PNG transparente de quem criou o logo."))
            else:
                os.replace(enviado, original)
                print("Aviso: " + msg)
        declaradas = list(contagem)
        pend.append(("Logo", "Arquivo vetorial", "pendente",
                     f"O logo veio em {formato_enviado}: serve para tela, mas não amplia sem perder "
                     "qualidade nem vai para gráfica.",
                     "Peça o SVG, AI, EPS ou PDF vetorial a quem criou o logo, ou mande vetorizar."))
        if max(info["largura"], info["altura"]) < 800:
            pend.append(("Logo", "Resolução baixa", "atencao",
                         f"O arquivo tem só {info['largura']}x{info['altura']}px.",
                         "Use uma versão com pelo menos 1000px de largura, ou o vetor."))
        if not transparente:
            pend.append(("Logo", "Fundo não transparente", "atencao",
                         f"O logo tem fundo sólido ({info.get('fundo')}): não dá para gerar as "
                         "versões negativa e de uma cor.",
                         "Peça um PNG com fundo transparente ou o vetor."))
    if not contagem:
        sys.exit("Não encontrei cores no logo. Confira se o arquivo abre normalmente.")

    lista, prim, sec = escolher_cores(contagem, args.primaria, args.secundaria)
    hexes = declaradas
    for i, a in enumerate(hexes):
        for b in hexes[i + 1:]:
            if distancia(a, b) < 0.025:
                pend.append(("Cores", f"{a} e {b} quase iguais", "atencao",
                             f"O logo usa {a} e {b}, que são praticamente a mesma cor.",
                             "Confirme qual é a oficial e unifique."))

    # versões do logo (a original é sempre a primeira)
    versoes = [{"id": "original", "nome": "Versão completa", "arquivo": os.path.relpath(original, saida),
                "fundo": "claro", "status": "identificado", "descricao": "O arquivo enviado."}]
    alvo = [("negativa", "Versão negativa", "#FFFFFF", "escuro",
             "Toda em branco. Para fundos escuros, fotos e a cor principal."),
            ("mono", "Versão uma cor", TINTA, "claro",
             "Toda em uma cor escura. Para impressão em uma cor, carimbos e documentos.")]
    multicolor = len(lista) > 1
    aviso = (" Confira: formas de cores diferentes que se sobrepõem viram uma mancha só." if multicolor else "")
    for vid, nome, cor, fundo, desc in alvo:
        if ext == "svg":
            arq = os.path.join(assets, f"logo-{vid}.svg")
            with open(arq, "w", encoding="utf-8") as f:
                f.write(recolorir_svg(open(logo, encoding="utf-8", errors="replace").read(), cor))
        elif transparente:
            arq = os.path.join(assets, f"logo-{vid}.png")
            recolorir_png(logo, arq, cor)
        else:
            versoes.append({"id": vid, "nome": nome, "arquivo": None, "fundo": fundo, "status": "pendente",
                            "descricao": desc,
                            "nota": "Não dá para gerar de um arquivo com fundo sólido. Peça o vetor ou um PNG transparente."})
            continue
        versoes.append({"id": vid, "nome": nome, "arquivo": os.path.relpath(arq, saida), "fundo": fundo,
                        "status": "sugerido", "descricao": desc, "nota": "Gerada automaticamente." + aviso})
    versoes.append({"id": "simbolo", "nome": "Símbolo", "arquivo": None, "fundo": "claro", "status": "pendente",
                    "descricao": "Só o desenho, sem o nome. Para avatar de rede social, favicon e ícone de app.",
                    "nota": "Recorte o símbolo do logo, se houver um separável."})

    proporcao = (info.get("largura") or 1) / (info.get("altura") or 1)
    horizontal = proporcao >= 2

    # cores
    def ficha(hx, papel):
        return {"hex": hx, "nome": nome_cor(hx, papel), "descricao": "", "pantone": None, "status": "identificado"}
    principal = ficha(prim, "principal")
    principal["descricao"] = "A cor que sustenta a marca. Títulos, destaques e elementos de base."
    secundarias = [ficha(c["hex"], "") for c in lista if c["hex"] != prim]
    if sec:
        secundarias.sort(key=lambda c: c["hex"] != sec)
    if not any(cores.hex_to_oklch(c["hex"])[0] > 0.97 for c in secundarias):
        branco = ficha("#FFFFFF", "")
        branco["status"] = "sugerido"
        secundarias.append(branco)
    part = {c["hex"]: c["participacao"] for c in lista}
    resto = [c for c in secundarias if c["hex"] in part][:4]
    soma = sum(part[c["hex"]] for c in resto) or 1
    proporcao_cores = [{"hex": prim, "nome": principal["nome"], "pct": 55}]
    for c in resto:
        proporcao_cores.append({"hex": c["hex"], "nome": c["nome"], "pct": max(3, round(45 * part[c["hex"]] / soma))})
    if cores.hex_to_oklch(prim)[1] < 0.03:
        pend.append(("Cores", "Cor de destaque", "pendente",
                     "O logo é só preto, branco ou cinza: falta uma cor de destaque para a marca.",
                     "Defina uma cor de destaque ou confirme que a marca é monocromática."))

    fonte_logo = item(None, "pendente", "Mande o nome da fonte do logo ou aprove uma parecida.")
    if info.get("fontes"):
        fonte_logo = item({"familia": info["fontes"][0], "google_fonts": False,
                           "descricao": "Uso exclusivo da identidade: logotipo, tagline e títulos de alta presença. Não use em textos corridos."},
                          "identificado", "Fonte declarada no próprio SVG do logo.")

    P = "pendente"
    data = {
        "versao_kit": 2,
        "gerado_em": datetime.date.today().isoformat(),
        "gerador": "brand-kit-builder",
        "documento": {"versao": "1.0", "tipo": "Documento interno", "ano": datetime.date.today().year,
                      "contato": "Em caso de dúvida, consulte a equipe de marca antes de aplicar."},
        "capa": {"fundo": prim, "logo": "negativa" if transparente else "original"},
        "marca": {
            "nome": args.nome,
            "tagline": item(None, P, "Frase curta que acompanha a marca."),
            "quem_somos": item(None, P, "O que a marca faz e para quem, em 2 ou 3 frases."),
            "proposito": item(None, P, "Por que a marca existe: o que ela quer mudar na vida das pessoas."),
            "pilares": item(None, P, "4 ou 5 valores, cada um com uma frase. Ex.: Acolhimento: tom próximo e seguro."),
        },
        "logo": {
            "principal": {"arquivo": os.path.relpath(original, saida), "formato": ext,
                          "largura": info.get("largura"), "altura": info.get("altura"),
                          "proporcao": round(proporcao, 3)},
            "versoes": versoes,
            "descricao": item("Esta é a versão completa da marca. Use sempre que o espaço permitir: em capas, "
                              "peças institucionais e na primeira impressão da marca para um novo público.", "sugerido"),
            "usos_preferenciais": item(["Materiais impressos", "Peças institucionais", "Embalagens",
                                        "Principais posts"], "sugerido"),
            "area_protecao": item({"fator": 0.25, "regra": "Mantenha sempre uma área livre ao redor da logo "
                                   "equivalente a 1/4 da altura dela (representada como X). Nenhum elemento "
                                   "(texto, imagem, borda ou outra logo) deve invadir esta área."}, "sugerido"),
            "tamanho_minimo": item({"impresso": "25 mm de largura" if horizontal else "15 mm de altura",
                                    "digital": "120 px de largura" if horizontal else "48 px de altura",
                                    "atencao": "Em tamanhos muito reduzidos, prefira a versão mais simples da "
                                               "logo: os detalhes da versão completa podem sumir."}, "sugerido"),
            "usos_incorretos": item([
                {"efeito": "distorcer", "titulo": "Não distorcer", "descricao": "Não esticar, achatar ou deformar a logo."},
                {"efeito": "rotacionar", "titulo": "Não rotacionar", "descricao": "Não inclinar nem girar a logo."},
                {"efeito": "trocar_cores", "titulo": "Não trocar cores", "descricao": "Não alterar as cores oficiais."},
                {"efeito": "sombra", "titulo": "Não aplicar sombra", "descricao": "Não adicionar sombras, brilhos ou efeitos extras."},
                {"efeito": "fundo_conflitante", "titulo": "Não usar em fundo conflitante", "descricao": "Evitar fundos que reduzam o contraste e a leitura."},
                {"efeito": "recortar", "titulo": "Não recortar partes", "descricao": "Não isolar elementos nem remover pedaços."},
            ], "sugerido"),
        },
        "cores": {
            "principal": principal,
            "secundarias": secundarias,
            "proporcao": item(proporcao_cores, "sugerido"),
        },
        "tipografia": {
            "logomarca": fonte_logo,
            "texto": item(None, P, "Fonte para textos em peças, sites e produtos."),
        },
        "estilo_visual": {
            "linguagem": item(None, P, "Tipo de traço, ilustração ou foto que combina com a marca."),
            "composicao": item(None, P, "Como os elementos se organizam nas peças."),
            "tratamento_cor": item(None, P, "Como as cores são usadas: saturadas, suaves, contrastes."),
            "evitar": item(None, P, "3 ou 4 coisas que a marca nunca deve parecer."),
        },
        "aplicacoes": item([
            {"titulo": "Materiais impressos", "versao": "original", "descricao": "Logo completa em destaque, com respiro generoso."},
            {"titulo": "Redes sociais", "versao": "simbolo", "descricao": "Símbolo no avatar; logo completa nos posts principais."},
            {"titulo": "Site e e-mail", "versao": "original", "descricao": "Logo no cabeçalho, sobre fundo claro."},
            {"titulo": "Embalagens", "versao": "negativa", "descricao": "Versão negativa sobre a cor principal da marca."},
        ], "sugerido"),
        "voz": {
            "atributos": item(None, P, "4 palavras que descrevem como a marca fala, cada uma com uma frase."),
            "diga": item(None, P, "4 ou 5 frases que soam como a marca."),
            "nao_diga": item(None, P, "4 ou 5 frases que a marca nunca diria."),
        },
        "pendencias_extras": [{"secao": s, "item": i, "tipo": t, "descricao": d, "como_resolver": r}
                              for s, i, t, d, r in pend],
    }
    with open(os.path.join(saida, "brand.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Logo: {ext.upper()} {info.get('largura')}x{info.get('altura')}"
          + ("" if transparente else "  (fundo sólido)"))
    print("Cores encontradas:")
    for c in lista:
        print(f"  {c['hex']}  {c['participacao'] * 100:5.1f}%  {c['nome']}")
    print(f"Principal: {prim}" + (f"  Secundária: {sec}" if sec else ""))
    print("Versões: " + ", ".join(f"{v['id']} ({v['status']})" for v in versoes))
    print(f"Alertas automáticos: {len(pend)}")
    print(f"\nEscrito: {os.path.join(saida, 'brand.json')}")
    print("Próximo passo: complete o brand.json (textos, fontes, nomes das cores) e rode 'montar'.")


# ------------------------------------------------------------------ montar


def ler_arquivo_base64(caminho):
    ext = os.path.splitext(caminho)[1].lower().lstrip(".")
    mime = {"svg": "image/svg+xml", "png": "image/png", "jpg": "image/jpeg",
            "jpeg": "image/jpeg", "webp": "image/webp"}.get(ext, "application/octet-stream")
    with open(caminho, "rb") as f:
        return f"data:{mime};base64," + base64.b64encode(f.read()).decode()


ROTULOS = {
    ("marca", "tagline"): ("A Marca", "Tagline"), ("marca", "quem_somos"): ("A Marca", "Quem somos"),
    ("marca", "proposito"): ("A Marca", "Propósito"), ("marca", "pilares"): ("A Marca", "Pilares"),
    ("logo", "descricao"): ("Logo", "Assinatura oficial"), ("logo", "usos_preferenciais"): ("Logo", "Usos preferenciais"),
    ("logo", "area_protecao"): ("Área de proteção", "Respiro mínimo"),
    ("logo", "tamanho_minimo"): ("Área de proteção", "Tamanho mínimo"),
    ("logo", "usos_incorretos"): ("Usos incorretos", "Lista"),
    ("cores", "proporcao"): ("Cores", "Proporção"),
    ("tipografia", "logomarca"): ("Tipografia", "Fonte da logomarca"), ("tipografia", "texto"): ("Tipografia", "Fonte de texto"),
    ("estilo_visual", "linguagem"): ("Estilo visual", "Linguagem gráfica"),
    ("estilo_visual", "composicao"): ("Estilo visual", "Composição"),
    ("estilo_visual", "tratamento_cor"): ("Estilo visual", "Tratamento de cor"),
    ("estilo_visual", "evitar"): ("Estilo visual", "O que evitar"),
    ("voz", "atributos"): ("Voz e tom", "Atributos"), ("voz", "diga"): ("Voz e tom", "Diga"),
    ("voz", "nao_diga"): ("Voz e tom", "Não diga"),
}


def revisar(data):
    pendentes, sugeridos = [], 0
    for (sec, chave), (s, i) in ROTULOS.items():
        it = data[sec][chave]
        if it["status"] == "pendente":
            pendentes.append({"secao": s, "item": i, "descricao": it.get("nota", "")})
        elif it["status"] == "sugerido":
            sugeridos += 1
    if data["aplicacoes"]["status"] == "pendente":
        pendentes.append({"secao": "Aplicações", "item": "Aplicações", "descricao": data["aplicacoes"].get("nota", "")})
    elif data["aplicacoes"]["status"] == "sugerido":
        sugeridos += 1
    for v in data["logo"]["versoes"]:
        if v["status"] == "pendente":
            pendentes.append({"secao": "Versões", "item": v["nome"], "descricao": v.get("nota", "")})
        elif v["status"] == "sugerido":
            sugeridos += 1
        elif v["status"] == "atencao":
            pass
    cs = [data["cores"]["principal"]] + data["cores"]["secundarias"]
    if not data["cores"]["principal"].get("pantone"):
        pendentes.append({"secao": "Cores", "item": "Pantone",
                          "descricao": "Códigos Pantone das cores.",
                          "como_resolver": "Peça a quem criou o logo ou à gráfica."})
    atencao = [v for v in data["logo"]["versoes"] if v["status"] == "atencao"]
    atencao = [{"secao": "Versões", "item": v["nome"], "descricao": v.get("nota", "")} for v in atencao]
    for p in data.get("pendencias_extras", []):
        (atencao if p["tipo"] == "atencao" else pendentes).append(p)
    return {"pendentes": pendentes, "atencao": atencao, "sugeridos": sugeridos}


def derivar(data):
    prim = data["cores"]["principal"]["hex"]
    todas = [data["cores"]["principal"]] + data["cores"]["secundarias"]
    for c in todas:
        c["hex"] = c["hex"].upper()
        c["_rgb"] = " / ".join(str(v) for v in cores.hex_to_rgb(c["hex"]))
        c["_cmyk"] = " / ".join(str(v) for v in cores.hex_to_cmyk(c["hex"]))
    coloridas = [c["hex"] for c in todas if cores.hex_to_oklch(c["hex"])[1] >= 0.03]
    acentos = coloridas or [prim, TINTA]
    sec = next((h for h in coloridas if h != prim), prim)
    extras = [x["hex"] for x in (data["cores"]["proporcao"]["valor"] or [])] if isinstance(
        data["cores"]["proporcao"].get("valor"), list) else []
    texto_sobre = {h: cores.texto_sobre(h) for h in set([c["hex"] for c in todas] + acentos + extras)}
    escuro = prim if cores.contrast_hex("#FFFFFF", prim) >= 3 else TINTA
    tag = data["marca"]["tagline"]
    tagline_cor = data["marca"].get("tagline_cor") or cores.escurecer_para_contraste(
        coloridas[2] if len(coloridas) > 2 else sec, alvo=3)
    t = data["tipografia"]
    fl = t["logomarca"]["valor"]["familia"] if t["logomarca"]["status"] != "pendente" and t["logomarca"].get("valor") else None
    ft = t["texto"]["valor"]["familia"] if t["texto"]["status"] != "pendente" and t["texto"].get("valor") else None
    fundo_capa = data["capa"]["fundo"]
    original = data["logo"]["versoes"][0]
    return {
        "marca_tinta": cores.escurecer_para_contraste(prim, alvo=3),
        "sublinhado": sec,
        "sublinhado_tinta": cores.escurecer_para_contraste(sec, alvo=3),
        "acentos": acentos,
        "texto_sobre": texto_sobre,
        "claras": [c["hex"] for c in todas if cores.contrast_hex(c["hex"], "#FFFFFF") < 1.3],
        "fundo_escuro": escuro,
        "capa_texto": cores.texto_sobre(fundo_capa),
        "cor_errada_fundo": acentos[-1],
        "tagline_cor": tagline_cor,
        "fonte_logo": fl, "fonte_texto": ft,
        "original_com_fundo": bool(data.get("_original_com_fundo")),
    }, original


def link_fontes(data):
    fams = []
    t = data["tipografia"]
    for chave in ("texto", "logomarca"):
        it = t[chave]
        v = it.get("valor") if it["status"] != "pendente" else None
        if v and v.get("google_fonts"):
            pesos = sorted(set(v.get("pesos") or [400]))
            fam = v["familia"].replace(" ", "+")
            fams.append(f"family={fam}:wght@{';'.join(str(p) for p in pesos)}")
    if not fams:
        return ""
    return ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
            '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
            f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{"&".join(fams)}&display=swap">')


MIME_FONTE = {"ttf": "font/ttf", "otf": "font/otf", "woff": "font/woff", "woff2": "font/woff2"}


def fontes_embutidas(pasta, data):
    """@font-face com os arquivos de fonte enviados (valor.arquivos no brand.json)."""
    regras = []
    for chave in ("logomarca", "texto"):
        it = data["tipografia"][chave]
        v = it.get("valor") if it["status"] != "pendente" else None
        for f in (v or {}).get("arquivos") or []:
            caminho = os.path.join(pasta, f["arquivo"])
            if not os.path.exists(caminho):
                print(f"Aviso: fonte não encontrada: {f['arquivo']}")
                continue
            ext = os.path.splitext(caminho)[1].lower().lstrip(".")
            with open(caminho, "rb") as fh:
                b64 = base64.b64encode(fh.read()).decode()
            fmt = {"ttf": "truetype", "otf": "opentype"}.get(ext, ext)
            regras.append(f"@font-face {{ font-family: \"{v['familia']}\"; "
                          f"src: url(data:{MIME_FONTE.get(ext, 'font/' + ext)};base64,{b64}) format(\"{fmt}\"); "
                          f"font-weight: {f.get('peso', 400)}; font-style: {f.get('estilo', 'normal')}; }}")
    return f"<style>\n{chr(10).join(regras)}\n</style>" if regras else ""


def fonte(args):
    """Confere se uma família existe no Google Fonts e quais pesos tem."""
    import difflib
    import urllib.request
    url = "https://fonts.google.com/metadata/fonts"
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            txt = r.read().decode("utf-8")
    except Exception as e:
        sys.exit(f"Não consegui consultar o Google Fonts ({e}). Pesquise na internet.")
    txt = txt[txt.index("{"):]
    fams = {f["family"]: f for f in json.loads(txt).get("familyMetadataList", [])}
    nome = args.nome.strip()
    achada = next((f for f in fams if f.lower() == nome.lower()), None)
    if achada:
        pesos = sorted({int(k.rstrip("i")) for k in fams[achada].get("fonts", {}) if k.rstrip("i").isdigit()})
        print(f"NO GOOGLE FONTS: {achada}  (categoria: {fams[achada].get('category')})")
        print(f"Pesos: {pesos}")
        print(f'No brand.json: {{"familia": "{achada}", "google_fonts": true, "pesos": {pesos}}}')
    else:
        parecidas = difflib.get_close_matches(nome, list(fams), n=5, cutoff=0.6)
        print(f"NÃO ESTÁ NO GOOGLE FONTS: {nome}")
        if parecidas:
            print("Nomes parecidos no Google Fonts (confira se é alguma delas): " + ", ".join(parecidas))
        print("Próximo passo: pesquisar na internet onde a fonte é distribuída; se não for gratuita "
              "e aberta, pedir à pessoa os arquivos (.ttf, .otf ou .woff2).")


def achar_chrome():
    for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              "/Applications/Chromium.app/Contents/MacOS/Chromium",
              "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"):
        if os.path.exists(c):
            return c
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge"):
        if shutil.which(n):
            return shutil.which(n)
    return None


def montar(args):
    pasta = os.path.abspath(args.pasta)
    data = json.load(open(os.path.join(pasta, "brand.json"), encoding="utf-8"))
    # o logo original tem fundo próprio? (raster sem transparência)
    orig = data["logo"]["versoes"][0]["arquivo"]
    if not orig.endswith(".svg"):
        try:
            from PIL import Image
            im = Image.open(os.path.join(pasta, orig)).convert("RGBA")
            data["_original_com_fundo"] = im.getextrema()[3][0] > 250
        except Exception:
            data["_original_com_fundo"] = False
    data["_derivado"], _ = derivar(data)
    data["_revisao"] = revisar(data)
    embutidos = {}
    for v in data["logo"]["versoes"]:
        if v.get("arquivo") and os.path.exists(os.path.join(pasta, v["arquivo"])):
            embutidos[v["arquivo"]] = ler_arquivo_base64(os.path.join(pasta, v["arquivo"]))
    data["_arquivos"] = embutidos

    template = open(os.path.join(AQUI, "template.html"), encoding="utf-8").read()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = (template.replace("/*__BRAND_DATA__*/null", payload)
            .replace("<!--__FONTES__-->", link_fontes(data) + "\n" + fontes_embutidas(pasta, data))
            .replace("__TITULO__", f"Manual de Marca · {data['marca']['nome']}"))
    destino = os.path.join(pasta, "manual-de-marca.html")
    with open(destino, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Gerado: {destino}")

    if not args.sem_pdf:
        chrome = achar_chrome()
        pdf = os.path.join(pasta, "manual-de-marca.pdf")
        if chrome:
            r = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                                "--virtual-time-budget=6000", f"--print-to-pdf={pdf}",
                                "file://" + destino], capture_output=True, timeout=120)
            if os.path.exists(pdf):
                print(f"        {pdf}")
            else:
                print("PDF não gerado (o navegador falhou). Abra o HTML e use o botão Exportar PDF.")
        else:
            print("PDF não gerado: Chrome/Edge não encontrado. Abra o HTML e use o botão Exportar PDF.")
    R = data["_revisao"]
    print(f"A definir: {len(R['pendentes'])} · Atenção: {len(R['atencao'])} · Sugestões: {R['sugeridos']}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("iniciar")
    a.add_argument("logo")
    a.add_argument("--nome", required=True)
    a.add_argument("--saida", required=True)
    a.add_argument("--primaria")
    a.add_argument("--secundaria")
    a.add_argument("--fundo", choices=["auto", "conectado", "manter"], default="auto",
                   help="PNG/JPG com fundo sólido: auto tira toda cor de fundo; conectado só a "
                        "ligada à borda; manter não mexe")
    b = sub.add_parser("montar")
    b.add_argument("pasta")
    b.add_argument("--sem-pdf", action="store_true", help="só gera o HTML")
    c = sub.add_parser("fonte", help="confere se uma fonte está no Google Fonts")
    c.add_argument("nome")
    args = p.parse_args()
    {"iniciar": iniciar, "montar": montar, "fonte": fonte}[args.cmd](args)


if __name__ == "__main__":
    main()
