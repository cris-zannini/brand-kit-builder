#!/usr/bin/env python3
"""brand-kit-do-logo: monta um brand kit a partir de um único arquivo de logo.

Uso:
  python3 brandkit.py iniciar <logo.svg|png|jpg> --nome "Marca" --saida <pasta>
                     [--primaria "#hex"] [--secundaria "#hex"]
      Analisa o logo, extrai as cores, gera a paleta, as versões do logo e
      escreve <pasta>/brand.json com o status de cada item.

  python3 brandkit.py montar <pasta>
      Lê <pasta>/brand.json e gera brandkit.html (com botão Exportar PDF),
      BRAND.md e tokens.css.

Status de cada item no brand.json:
  identificado  veio do logo, sem dúvida
  sugerido      derivado ou proposto; precisa da aprovação da pessoa
  pendente      não dá para tirar do logo; falta informação
  atencao       inconsistência ou problema encontrado

SVG funciona só com a biblioteca padrão. PNG/JPG precisam do Pillow
(pip install pillow). Parte da skill brand-kit-do-logo, de Cristiano Zannini (MIT).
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


# ------------------------------------------------------------------ iniciar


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
        # logo neutro: usa a cor mais escura que aparecer
        prim = min(lista, key=lambda c: cores.hex_to_oklch(c["hex"])[0])["hex"]
    else:
        prim = "#111111"
    sec = secundaria.upper() if secundaria else None
    if not sec:
        ph = cores.hex_to_oklch(prim)[2]
        for c in coloridas:
            if c["hex"] != prim and cores.hue_distance(cores.hex_to_oklch(c["hex"])[2], ph) > 30:
                sec = c["hex"]
                break
    for c in lista:
        if c["hex"] == prim:
            c["papel"] = "principal"
        elif c["hex"] == sec:
            c["papel"] = "secundária"
        elif c["neutra"]:
            c["papel"] = "neutra do logo"
        else:
            c["papel"] = "apoio"
    return lista, prim, sec


def ficha_cor(hx, papel, participacao, status="identificado", nota=""):
    L, C, H = cores.hex_to_oklch(hx)
    return {
        "hex": hx, "rgb": list(cores.hex_to_rgb(hx)), "oklch": cores.oklch_css(L, C, H),
        "cmyk": item(list(cores.hex_to_cmyk(hx)), "sugerido",
                     "Conversão automática. Peça à gráfica uma prova antes de imprimir."),
        "pantone": item(None, "pendente", "Só um catálogo Pantone ou a gráfica define."),
        "nome": cores.hue_name(H, C, L), "papel": papel, "participacao": participacao,
        "status": status, "nota": nota,
    }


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

    pendencias = []
    info = {}
    if ext == "svg":
        texto = open(logo, encoding="utf-8", errors="replace").read()
        info = info_svg(texto)
        contagem = cores_do_svg(texto)
        declaradas = list(contagem)
        png = rasterizar_svg(logo)
        if png:
            # pondera pelas áreas reais, mas mantém os hex exatos do SVG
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
            info["area_medida"] = True
        if info.get("tem_imagem_embutida"):
            pendencias.append(("Logo", "SVG com imagem embutida", "atencao",
                               "O SVG contém uma imagem bitmap dentro: não é um vetor de verdade e "
                               "perde qualidade ao ampliar.", "Peça o arquivo vetorial original."))
        formato = "svg"
    else:
        contagem, info = cores_do_raster(logo)
        formato = "raster"
        declaradas = []
        pendencias.append(("Logo", "Arquivo vetorial (SVG)", "pendente",
                           f"O logo veio em {ext.upper()}: serve para tela, mas não amplia sem "
                           "perder qualidade nem vai para gráfica.",
                           "Peça o SVG, AI, EPS ou PDF vetorial a quem criou o logo, ou mande vetorizar."))
        if max(info["largura"], info["altura"]) < 800:
            pendencias.append(("Logo", "Resolução baixa", "atencao",
                               f"O arquivo tem só {info['largura']}x{info['altura']}px.",
                               "Use uma versão com pelo menos 1000px de largura, ou o vetor."))
        if not info.get("transparente"):
            pendencias.append(("Logo", "Fundo não transparente", "atencao",
                               f"O logo tem fundo sólido ({info.get('fundo')}): não dá para "
                               "colocá-lo sobre outras cores nem gerar a versão negativa.",
                               "Peça um PNG com fundo transparente ou o vetor."))

    if not contagem:
        sys.exit("Não encontrei cores no logo. Confira se o arquivo abre normalmente.")

    lista, prim, sec = escolher_cores(contagem, args.primaria, args.secundaria)

    # cores quase iguais = provável inconsistência (no SVG, olha as cores declaradas,
    # antes da medição de área juntar as parecidas)
    hexes = declaradas if formato == "svg" else [c["hex"] for c in lista]
    for i, a in enumerate(hexes):
        for b in hexes[i + 1:]:
            if distancia(a, b) < 0.025:
                pendencias.append(("Cores", f"{a} e {b} quase iguais", "atencao",
                                   f"O logo usa {a} e {b}, que são praticamente a mesma cor. "
                                   "Normalmente é um erro de arquivo.",
                                   "Confirme qual é a oficial e unifique."))

    fichas = []
    for c in lista:
        nota = "Cor escolhida como principal: a cor não neutra que ocupa mais área no logo." \
            if c["papel"] == "principal" and not args.primaria else ""
        fichas.append(ficha_cor(c["hex"], c["papel"], c["participacao"], "identificado", nota))

    # tokens
    tokens, notas_paleta = cores.gerar_paleta(prim, sec)
    tokens_css = {m: {k: cores.oklch_css(*v) for k, v in t.items()} for m, t in tokens.items()}
    pc = cores.hex_to_oklch(prim)
    if pc[1] < 0.03:
        pendencias.append(("Cores", "Cor de destaque", "pendente",
                           "O logo é só preto, branco ou cinza. A paleta funciona em tons neutros, "
                           "mas falta uma cor de destaque para botões e links.",
                           "Defina uma cor de destaque (ou confirme que a marca é monocromática)."))
    for n in notas_paleta:
        if "neutro" not in n:
            pendencias.append(("Cores", "Ajuste da paleta", "atencao", n, "Confira no kit e aprove."))

    # contraste das cores do logo sobre claro e escuro
    escuro = cores.oklch_to_hex(*tokens["dark"]["background"])
    claro = cores.oklch_to_hex(*tokens["light"]["background"])
    principal_escuro = cores.contrast_hex(prim, escuro)
    principal_claro = cores.contrast_hex(prim, claro)

    # versões do logo
    versoes = [{"id": "original", "nome": "Original", "arquivo": os.path.relpath(original, saida),
                "fundo": "claro", "status": "identificado", "nota": "O arquivo enviado."}]
    tinta = cores.oklch_to_hex(*tokens["light"]["foreground"])
    alvo_versoes = [("negativa", "Negativa (branca)", "#FFFFFF", "escuro",
                     "Para fundos escuros e fotos."),
                    ("mono-escura", "Uma cor, escura", tinta, "claro",
                     "Para impressão em uma cor, carimbos e documentos."),
                    ("mono-marca", "Uma cor, cor principal", prim, "claro",
                     "Para fundos claros quando o logo original tem muitas cores.")]
    if pc[1] < 0.03:
        # logo neutro: a versão "uma cor" seria igual ao original
        alvo_versoes = alvo_versoes[:1] if len(lista) == 1 else alvo_versoes[:2]
    coloridas_no_logo = sum(1 for c in lista if not c["neutra"]) + (1 if any(c["neutra"] for c in lista) else 0)
    aviso_mono = (" Confira: formas de cores diferentes que se sobrepõem viram uma só mancha "
                  "nesta versão." if coloridas_no_logo > 1 else "")
    if formato == "svg":
        texto = open(logo, encoding="utf-8", errors="replace").read()
        for vid, nome, cor, fundo, nota in alvo_versoes:
            nota = nota + aviso_mono
            arq = os.path.join(assets, f"logo-{vid}.svg")
            with open(arq, "w", encoding="utf-8") as f:
                f.write(recolorir_svg(texto, cor))
            versoes.append({"id": vid, "nome": nome, "arquivo": os.path.relpath(arq, saida),
                            "fundo": fundo, "status": "sugerido", "nota": nota})
    elif info.get("transparente"):
        for vid, nome, cor, fundo, nota in alvo_versoes:
            nota = nota + aviso_mono
            arq = os.path.join(assets, f"logo-{vid}.png")
            recolorir_png(logo, arq, cor)
            versoes.append({"id": vid, "nome": nome, "arquivo": os.path.relpath(arq, saida),
                            "fundo": fundo, "status": "sugerido",
                            "nota": nota + " Gerada do PNG: vale refazer a partir do vetor."})
    else:
        versoes.append({"id": "negativa", "nome": "Negativa (branca)", "arquivo": None,
                        "fundo": "escuro", "status": "pendente",
                        "nota": "Não dá para gerar de um arquivo com fundo sólido."})

    proibidos = [
        "Distorcer (esticar ou achatar)",
        "Girar ou inclinar",
        "Trocar as cores fora das versões oficiais",
        "Aplicar sombra, brilho, contorno ou degradê",
        "Colocar sobre fundos ou fotos que tirem a leitura",
        "Reescrever o nome com outra fonte",
    ]
    if principal_escuro < 3:
        proibidos.insert(4, "Usar a versão original sobre fundo escuro (use a negativa)")
    if principal_claro < 3:
        pendencias.append(("Logo", "Logo original em fundo claro", "atencao",
                           f"A cor principal do logo tem pouco contraste sobre fundo claro "
                           f"({principal_claro:.1f}:1). Pode sumir em fundos brancos.",
                           "Use a versão de uma cor escura em fundos claros ou crie um fundo de apoio."))

    proporcao = (info.get("largura") or 1) / (info.get("altura") or 1)
    horizontal = proporcao >= 2

    tipo_titulos = item(None, "pendente",
                        "Não dá para saber a fonte de um logo com letras em curvas. Mande o nome "
                        "da fonte do logo ou aprove uma semelhante.")
    if info.get("fontes"):
        tipo_titulos = item({"familia": info["fontes"][0], "google_fonts": False, "pesos": [400, 700]},
                            "identificado", "Fonte declarada no próprio SVG do logo.")

    data = {
        "versao_kit": 1,
        "gerado_em": datetime.date.today().isoformat(),
        "gerador": "brand-kit-do-logo",
        "marca": {
            "nome": args.nome,
            "slogan": item(None, "pendente", "Não aparece no logo."),
            "posicionamento": item(None, "pendente",
                                   "Uma frase: para quem é, o que entrega, qual resultado."),
        },
        "logo": {
            "original": {"arquivo": os.path.relpath(original, saida), "formato": ext,
                         "largura": info.get("largura"), "altura": info.get("altura"),
                         "proporcao": round(proporcao, 3), "tem_texto": info.get("tem_texto"),
                         "tem_gradiente": info.get("tem_gradiente", False)},
            "versoes": versoes,
            "simbolo": item(None, "pendente",
                            "Versão só com o símbolo (sem o nome), para favicon e avatar. "
                            "Se o logo tiver um símbolo separável, recorte-o; senão, use a inicial."),
            "area_protecao": item("25% da altura do logo em volta de todos os lados", "sugerido",
                                  "Espaço livre mínimo ao redor do logo."),
            "tamanho_minimo": item({"digital": "120px de largura" if horizontal else "32px de altura",
                                    "impresso": "25mm de largura" if horizontal else "10mm de altura"},
                                   "sugerido", "Abaixo disso o logo perde leitura. Teste em tela e impresso."),
            "usos_proibidos": item(proibidos, "sugerido", "Regras padrão; acrescente as da marca."),
        },
        "cores": {
            "logo": fichas,
            "principal": prim,
            "secundaria": sec,
        },
        "tokens": {
            "light": tokens_css["light"], "dark": tokens_css["dark"],
            "status": "sugerido",
            "nota": "Paleta completa derivada da cor principal do logo, nos nomes de variável do "
                    "shadcn/ui. Neutros, erro, sucesso, alerta e modo escuro são propostas.",
        },
        "tipografia": {
            "titulos": tipo_titulos,
            "texto": item(None, "pendente", "Fonte para textos longos e interface."),
            "escala": item([
                {"nome": "Display", "tamanho": 48, "altura": 1.05, "peso": 700},
                {"nome": "Título 1", "tamanho": 36, "altura": 1.1, "peso": 700},
                {"nome": "Título 2", "tamanho": 24, "altura": 1.2, "peso": 600},
                {"nome": "Corpo", "tamanho": 16, "altura": 1.55, "peso": 400},
                {"nome": "Legenda", "tamanho": 13, "altura": 1.4, "peso": 500},
            ], "sugerido", "Escala base para tela; ajuste à personalidade da marca."),
        },
        "forma": {
            "raio": item("0.5rem", "sugerido", "Arredondamento dos cantos de botões, cards e campos."),
            "bordas": item("1px, cor --border", "sugerido", ""),
            "sombras": item("Sutis, só em elementos flutuantes (menus, modais)", "sugerido", ""),
        },
        "voz": {
            "personalidade": item(None, "pendente", "3 palavras que descrevem como a marca fala."),
            "faca": item(None, "pendente", "3 regras do que fazer ao escrever, com exemplo."),
            "evite": item(None, "pendente", "3 regras do que evitar, com exemplo."),
        },
        "imagens": {
            "fotografia": item(None, "pendente", "Estilo de foto: luz, enquadramento, temas."),
            "ilustracao": item(None, "pendente", "Se a marca usa ilustração, e em que estilo."),
            "icones": item("Lucide (traço de 2px, cantos arredondados)", "sugerido",
                           "Biblioteca gratuita, combina com a maioria dos logos. Troque se "
                           "o traço não combinar com o do logo."),
        },
        "pendencias_extras": [
            {"secao": s, "item": i, "tipo": t, "descricao": d, "como_resolver": r}
            for s, i, t, d, r in pendencias
        ],
    }
    with open(os.path.join(saida, "brand.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Logo: {ext.upper()} {info.get('largura')}x{info.get('altura')}")
    print("Cores encontradas:")
    for c in lista:
        print(f"  {c['hex']}  {c['participacao'] * 100:5.1f}%  {c['nome']:<14} {c['papel']}")
    print(f"Principal: {prim}" + (f"  Secundária: {sec}" if sec else ""))
    print(f"Versões do logo: {', '.join(v['id'] for v in versoes)}")
    print(f"Pendências e alertas automáticos: {len(pendencias)}")
    print(f"\nEscrito: {os.path.join(saida, 'brand.json')}")
    print("Próximo passo: revise tipografia, forma e voz no brand.json e rode 'montar'.")


# ------------------------------------------------------------------ montar


def ler_arquivo_base64(caminho):
    ext = os.path.splitext(caminho)[1].lower().lstrip(".")
    mime = {"svg": "image/svg+xml", "png": "image/png", "jpg": "image/jpeg",
            "jpeg": "image/jpeg", "webp": "image/webp"}.get(ext, "application/octet-stream")
    with open(caminho, "rb") as f:
        return f"data:{mime};base64," + base64.b64encode(f.read()).decode()


def coletar_pendencias(data):
    """Junta todo item pendente/atencao do brand.json numa lista única."""
    saida = []
    secoes = {"marca": "Marca", "logo": "Logo", "tipografia": "Tipografia", "forma": "Forma",
              "voz": "Voz", "imagens": "Imagens"}
    rotulos = {"slogan": "Slogan", "posicionamento": "Posicionamento",
               "simbolo": "Símbolo / favicon", "area_protecao": "Área de proteção",
               "tamanho_minimo": "Tamanho mínimo", "usos_proibidos": "Usos proibidos",
               "titulos": "Fonte dos títulos", "texto": "Fonte do texto", "escala": "Escala",
               "raio": "Arredondamento", "bordas": "Bordas", "sombras": "Sombras",
               "personalidade": "Personalidade", "faca": "Faça", "evite": "Evite",
               "fotografia": "Fotografia", "ilustracao": "Ilustração", "icones": "Ícones"}
    for chave, titulo in secoes.items():
        bloco = data.get(chave, {})
        for k, v in bloco.items():
            if isinstance(v, dict) and v.get("status") in ("pendente", "atencao"):
                saida.append({"secao": titulo, "item": rotulos.get(k, k), "tipo": v["status"],
                              "descricao": v.get("nota", ""), "como_resolver": ""})
    for v in data["logo"]["versoes"]:
        if v["status"] in ("pendente", "atencao"):
            saida.append({"secao": "Logo", "item": f"Versão {v['nome']}", "tipo": v["status"],
                          "descricao": v.get("nota", ""), "como_resolver": ""})
    for c in data["cores"]["logo"]:
        if c["pantone"]["status"] == "pendente":
            saida.append({"secao": "Cores", "item": "Pantone", "tipo": "pendente",
                          "descricao": "Códigos Pantone das cores do logo.",
                          "como_resolver": "Peça a quem criou o logo ou à gráfica."})
            break
    for p in data["contraste"]:
        if not p["ok"]:
            saida.append({"secao": "Cores", "item": f"Contraste {p['texto']} / {p['fundo']} ({p['modo']})",
                          "tipo": "atencao", "descricao": f"{p['razao']}:1, abaixo de 4.5:1.",
                          "como_resolver": "Ajuste a luminosidade de uma das duas cores."})
    saida.extend(data.get("pendencias_extras", []))
    return saida


def tokens_para_css(data):
    linhas = [f"/* Tokens da marca {data['marca']['nome']}, gerados por brand-kit-do-logo em "
              f"{data['gerado_em']}.", "   Nomes de variável do shadcn/ui: cole em app/globals.css. */", ""]
    for modo, seletor in (("light", ":root"), ("dark", ".dark")):
        linhas.append(seletor + " {")
        for k, v in data["tokens"][modo].items():
            linhas.append(f"  --{k}: {v};")
        if modo == "light":
            linhas.append(f"  --radius: {data['forma']['raio']['valor'] or '0.5rem'};")
        linhas.append("}")
        linhas.append("")
    return "\n".join(linhas)


def valor_md(it):
    v = it.get("valor")
    marca = {"identificado": "✓ identificado", "sugerido": "◆ sugerido",
             "pendente": "○ pendente", "atencao": "! atenção"}[it["status"]]
    if v is None:
        texto = "—"
    elif isinstance(v, list):
        texto = "; ".join(str(x) if not isinstance(x, dict) else ", ".join(
            f"{k} {w}" for k, w in x.items()) for x in v)
    elif isinstance(v, dict):
        texto = ", ".join(f"{k}: {w}" for k, w in v.items())
    else:
        texto = str(v)
    nota = f" ({it['nota']})" if it.get("nota") else ""
    return f"{texto} `{marca}`{nota}"


def gerar_brand_md(data, pendencias):
    m = data["marca"]
    L = [f"# {m['nome']}: brand kit", "",
         f"Gerado em {data['gerado_em']} por brand-kit-do-logo a partir de um único logo. "
         "Leia este arquivo antes de qualquer trabalho que envolva logo, cores, fontes, textos, "
         "e-mails, imagens para redes sociais ou favicon.", "",
         "Status: `✓ identificado` veio do logo · `◆ sugerido` precisa de aprovação · "
         "`○ pendente` falta informação · `! atenção` inconsistência.", "",
         "## Marca", "",
         f"- Nome: {m['nome']}",
         f"- Slogan: {valor_md(m['slogan'])}",
         f"- Posicionamento: {valor_md(m['posicionamento'])}", "",
         "## Logo", ""]
    for v in data["logo"]["versoes"]:
        L.append(f"- {v['nome']}: `{v['arquivo'] or 'sem arquivo'}` (fundo {v['fundo']}, {v['status']})")
    lg = data["logo"]
    L += [f"- Símbolo / favicon: {valor_md(lg['simbolo'])}",
          f"- Área de proteção: {valor_md(lg['area_protecao'])}",
          f"- Tamanho mínimo: {valor_md(lg['tamanho_minimo'])}",
          f"- Nunca: {valor_md(lg['usos_proibidos'])}", "",
          "## Cores do logo", "",
          "| Cor | HEX | RGB | CMYK (aprox.) | Pantone | Papel |", "|---|---|---|---|---|---|"]
    for c in data["cores"]["logo"]:
        cm = "/".join(str(x) for x in c["cmyk"]["valor"])
        pt = c["pantone"]["valor"] or "pendente"
        L.append(f"| {c['nome']} | {c['hex']} | {', '.join(map(str, c['rgb']))} | {cm} | {pt} | {c['papel']} |")
    L += ["", f"Paleta completa (claro e escuro): `tokens.css` ({data['tokens']['status']}).", "",
          "Contraste (WCAG AA, mínimo 4.5:1):", ""]
    for p in data["contraste"]:
        L.append(f"- {'ok' if p['ok'] else 'FALHA'} {p['razao']}:1 {p['texto']} sobre {p['fundo']} ({p['modo']})")
    t = data["tipografia"]
    L += ["", "## Tipografia", "",
          f"- Títulos: {valor_md(t['titulos'])}", f"- Texto: {valor_md(t['texto'])}",
          f"- Escala: {valor_md(t['escala'])}", "",
          "## Forma", ""]
    for k, rot in (("raio", "Arredondamento"), ("bordas", "Bordas"), ("sombras", "Sombras")):
        L.append(f"- {rot}: {valor_md(data['forma'][k])}")
    L += ["", "## Voz", ""]
    for k, rot in (("personalidade", "Personalidade"), ("faca", "Faça"), ("evite", "Evite")):
        L.append(f"- {rot}: {valor_md(data['voz'][k])}")
    L += ["", "## Imagens", ""]
    for k, rot in (("fotografia", "Fotografia"), ("ilustracao", "Ilustração"), ("icones", "Ícones")):
        L.append(f"- {rot}: {valor_md(data['imagens'][k])}")
    L += ["", "## Pendências", ""]
    for p in pendencias:
        extra = f" Como resolver: {p['como_resolver']}" if p.get("como_resolver") else ""
        L.append(f"- [{p['tipo']}] {p['secao']} · {p['item']}: {p['descricao']}{extra}")
    L += ["", "## Arquivos", "", "- `brandkit.html`: brand kit visual (botão Exportar PDF)",
          "- `tokens.css`: variáveis de cor para o código", "- `assets/`: versões do logo", ""]
    return "\n".join(L)


def montar(args):
    pasta = os.path.abspath(args.pasta)
    caminho = os.path.join(pasta, "brand.json")
    data = json.load(open(caminho, encoding="utf-8"))

    # recalcula contraste a partir dos tokens (podem ter sido editados à mão)
    tokens = {m: {k: cores.parse_oklch(v) for k, v in data["tokens"][m].items()}
              for m in ("light", "dark")}
    data["contraste"] = cores.checar_contraste(tokens)
    # hex dos tokens, para o HTML mostrar
    data["tokens_hex"] = {m: {k: cores.oklch_to_hex(*v) for k, v in tokens[m].items()}
                          for m in tokens}
    pendencias = coletar_pendencias(data)
    data["pendencias"] = pendencias

    embutidos = {}
    for v in data["logo"]["versoes"]:
        if v.get("arquivo"):
            embutidos[v["arquivo"]] = ler_arquivo_base64(os.path.join(pasta, v["arquivo"]))
    simb = data["logo"]["simbolo"]
    if simb.get("valor") and isinstance(simb["valor"], str) and os.path.exists(
            os.path.join(pasta, simb["valor"])):
        embutidos[simb["valor"]] = ler_arquivo_base64(os.path.join(pasta, simb["valor"]))
    data["_arquivos"] = embutidos
    data["_tokens_css"] = tokens_para_css(data)

    template = open(os.path.join(AQUI, "template.html"), encoding="utf-8").read()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = template.replace("/*__BRAND_DATA__*/null", payload).replace(
        "__TITULO__", f"{data['marca']['nome']} · Brand kit")
    with open(os.path.join(pasta, "brandkit.html"), "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(pasta, "tokens.css"), "w", encoding="utf-8") as f:
        f.write(data["_tokens_css"])
    with open(os.path.join(pasta, "BRAND.md"), "w", encoding="utf-8") as f:
        f.write(gerar_brand_md(data, pendencias))
    # grava o contraste calculado de volta, para o brand.json ficar coerente
    salvo = {k: v for k, v in data.items() if not k.startswith("_") and k not in ("tokens_hex", "pendencias")}
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(salvo, f, ensure_ascii=False, indent=2)

    contagem = Counter(p["tipo"] for p in pendencias)
    falhas = sum(1 for p in data["contraste"] if not p["ok"])
    print(f"Gerado: {os.path.join(pasta, 'brandkit.html')}")
    print(f"        {os.path.join(pasta, 'BRAND.md')}")
    print(f"        {os.path.join(pasta, 'tokens.css')}")
    print(f"Pendências: {contagem.get('pendente', 0)} · Atenção: {contagem.get('atencao', 0)} · "
          f"Contraste reprovado: {falhas}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("iniciar")
    a.add_argument("logo")
    a.add_argument("--nome", required=True)
    a.add_argument("--saida", required=True)
    a.add_argument("--primaria")
    a.add_argument("--secundaria")
    b = sub.add_parser("montar")
    b.add_argument("pasta")
    args = p.parse_args()
    iniciar(args) if args.cmd == "iniciar" else montar(args)


if __name__ == "__main__":
    main()
