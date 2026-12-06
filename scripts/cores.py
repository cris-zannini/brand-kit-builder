"""Funções de cor: hex <-> OKLCH, gamut sRGB, contraste WCAG e geração de paleta.

Parte da skill brand-kit-do-logo, de Cristiano Zannini (licença MIT).
Só usa a biblioteca padrão do Python (3.9+).
"""
import math

# ---------------------------------------------------------------- conversões


def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c):
    c = min(max(c, 0.0), 1.0)
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def hex_to_rgb(h):
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#" + "".join(f"{max(0, min(255, round(v))):02X}" for v in rgb)


def hex_to_oklch(h):
    r, g, b = (_lin(v / 255) for v in hex_to_rgb(h))
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = (math.copysign(abs(x) ** (1 / 3), x) for x in (l, m, s))
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    bb = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    C = math.hypot(a, bb)
    H = math.degrees(math.atan2(bb, a)) % 360
    if C < 0.0005:
        C, H = 0.0, 0.0
    return (L, C, H)


def _oklch_to_linear(L, C, H):
    a, b = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )


def in_gamut(L, C, H, eps=0.0005):
    return all(-eps <= v <= 1 + eps for v in _oklch_to_linear(L, C, H))


def clamp_chroma(L, C, H):
    """Reduz o croma até a cor caber no sRGB (mantém L e H)."""
    if in_gamut(L, C, H):
        return (L, C, H)
    lo, hi = 0.0, C
    for _ in range(30):
        mid = (lo + hi) / 2
        if in_gamut(L, mid, H):
            lo = mid
        else:
            hi = mid
    return (L, lo, H)


def oklch_to_hex(L, C, H):
    L, C, H = clamp_chroma(L, C, H)
    return rgb_to_hex(tuple(_gam(v) * 255 for v in _oklch_to_linear(L, C, H)))


def oklch_css(L, C, H):
    L, C, H = clamp_chroma(L, C, H)
    return f"oklch({L:.3f} {C:.3f} {H:.1f})"


def parse_oklch(css):
    inner = css.strip()[len("oklch("):-1]
    L, C, H = (float(x) for x in inner.split("/")[0].split()[:3])
    return (L, C, H)


def hex_to_cmyk(h):
    """Conversão ingênua RGB -> CMYK. Serve só de ponto de partida: a gráfica confirma."""
    r, g, b = (v / 255 for v in hex_to_rgb(h))
    k = 1 - max(r, g, b)
    if k >= 1:
        return (0, 0, 0, 100)
    c, m, y = ((1 - x - k) / (1 - k) for x in (r, g, b))
    return tuple(round(v * 100) for v in (c, m, y, k))


# ---------------------------------------------------------------- contraste


def luminance_hex(h):
    r, g, b = (_lin(v / 255) for v in hex_to_rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_hex(a, b):
    la, lb = sorted((luminance_hex(a), luminance_hex(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def contrast_oklch(c1, c2):
    return contrast_hex(oklch_to_hex(*c1), oklch_to_hex(*c2))


# ---------------------------------------------------------------- classificação


def hue_distance(h1, h2):
    d = abs(h1 - h2) % 360
    return min(d, 360 - d)


def is_neutral(hex_color, chroma_limit=0.03):
    return hex_to_oklch(hex_color)[1] < chroma_limit


def hue_name(H, C=1.0, L=0.5):
    if C < 0.03:
        if L > 0.9:
            return "branco"
        if L < 0.25:
            return "preto"
        return "cinza"
    # Limites medidos em OKLCH: vermelho puro ~29, laranja ~70, amarelo ~110,
    # verde ~142-152, ciano ~195, azul ~260, roxo/magenta ~328.
    names = [(15, "rosa"), (45, "vermelho"), (65, "laranja"), (95, "âmbar"),
             (120, "amarelo"), (140, "verde-limão"), (180, "verde"), (215, "turquesa"),
             (250, "azul-claro"), (275, "azul"), (300, "violeta"), (340, "roxo"),
             (360, "rosa")]
    for limit, name in names:
        if H < limit:
            return name
    return "rosa"


# ---------------------------------------------------------------- paleta

# Pares de texto sobre fundo conferidos (mesmos nomes de variável do shadcn/ui).
PARES = [
    ("primary-foreground", "primary"),
    ("foreground", "background"),
    ("muted-foreground", "background"),
    ("muted-foreground", "muted"),
    ("card-foreground", "card"),
    ("secondary-foreground", "secondary"),
    ("accent-foreground", "accent"),
    ("destructive", "background"),
    ("sidebar-foreground", "sidebar"),
    ("sidebar-primary-foreground", "sidebar-primary"),
]


def _fg_for(bg, dark_text, light_text):
    """Escolhe o texto (claro ou escuro) com mais contraste sobre bg."""
    if contrast_oklch(dark_text, bg) >= contrast_oklch(light_text, bg):
        return dark_text
    return light_text


def _push_contrast(fg, bg, target=4.5, step=0.005):
    """Muda só o L do texto até atingir o contraste alvo.

    Tenta escurecer e clarear e fica com o menor desvio que funciona. Se nenhum
    funcionar (fundo de luminosidade média), devolve o extremo com mais contraste;
    o par aparece reprovado na tabela de contraste do kit.
    """
    L0, C, H = fg
    best = None
    for direction in (-1, 1):
        L = L0
        while 0.0 <= L <= 1.0:
            if contrast_oklch((L, C, H), bg) >= target:
                if best is None or abs(L - L0) < abs(best - L0):
                    best = L
                break
            L += direction * step
    if best is not None:
        return (round(best, 4), C, H)
    black, white = (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)
    return black if contrast_oklch(black, bg) >= contrast_oklch(white, bg) else white


def neutral_hue(primary):
    """Matiz dos neutros. Primário vermelho/laranja/rosa vira creme (H 70), senão o próprio H."""
    L, C, H = primary
    if C < 0.03:
        return (0.0, 0.0)  # marca neutra: neutros cinza puro
    if H < 50 or H > 340:
        return (70.0, 1.0)
    return (H, 1.0)


def _status_colors(primary_h, mode):
    """Erro, sucesso, alerta e informação, afastados do matiz da marca."""
    base = {"destructive": 27.0, "success": 150.0, "warning": 75.0, "info": 245.0}
    out = {}
    for name, h in base.items():
        if hue_distance(h, primary_h) < 25:
            h = (h - 18) % 360 if name == "destructive" else (h + 25) % 360
        if mode == "light":
            out[name] = clamp_chroma(0.55 if name != "warning" else 0.62, 0.2, h)
        else:
            out[name] = clamp_chroma(0.70 if name != "warning" else 0.80, 0.17, h)
    return out


def _chart(primary, mode):
    L0 = 0.58 if mode == "light" else 0.72
    hues = [primary[2]]
    for h in (150, 245, 80, 310, 25, 200):
        if len(hues) == 5:
            break
        if all(hue_distance(h, x) >= 40 for x in hues):
            hues.append(float(h))
    chroma = max(primary[1], 0.10) if primary[1] >= 0.03 else 0.10
    out = []
    for i, h in enumerate(hues):
        C = min(chroma, 0.16)
        if i == 0 and primary[1] < 0.03:
            out.append((L0, 0.0, 0.0))
        else:
            out.append(clamp_chroma(L0 + (0.06 if 60 <= h <= 110 else 0), C, h))
    return out


def gerar_paleta(primary_hex, secondary_hex=None):
    """Gera tokens claro/escuro (nomes do shadcn/ui) a partir da cor principal do logo.

    Retorna (tokens, notas): tokens = {"light": {nome: (L,C,H)}, "dark": {...}}.
    """
    notas = []
    P = hex_to_oklch(primary_hex)
    nh, use_c = neutral_hue(P)
    c_small = 0.006 * use_c
    c_soft = 0.012 * use_c
    white = (0.985, c_small * 0.6, nh)
    ink = (0.205, 0.012 * use_c, nh)

    if P[1] < 0.03:
        notas.append("O logo é neutro (preto, branco ou cinza): a cor principal ficou neutra e a "
                     "cor de destaque está pendente.")

    # ---------------- claro
    light = {}
    light["background"] = (0.99, c_small * 0.5, nh)
    light["foreground"] = ink
    light["card"] = (1.0, 0.0, 0.0) if use_c == 0 else (0.997, c_small * 0.3, nh)
    light["card-foreground"] = ink
    light["popover"] = light["card"]
    light["popover-foreground"] = ink
    prim = P
    if P[0] > 0.80:
        # Cor muito clara (amarelo, pastel): como fundo de botão vai bem, mas o texto sobre ela é escuro.
        notas.append("A cor do logo é muito clara: funciona como fundo, mas não como cor de texto "
                     "sobre branco. Para links e textos, use a versão escura gerada.")
    light["primary"] = prim
    light["primary-foreground"] = _fg_for(prim, ink, white)
    light["secondary"] = (0.955, c_soft, nh)
    light["secondary-foreground"] = (0.30, 0.02 * use_c, nh)
    light["muted"] = (0.96, c_soft * 0.8, nh)
    light["muted-foreground"] = (0.54, 0.015 * use_c, nh)
    light["accent"] = (0.945, c_soft * 1.2, nh)
    light["accent-foreground"] = ink
    light["border"] = (0.905, c_soft, nh)
    light["input"] = light["border"]
    light["ring"] = clamp_chroma(min(max(P[0] + 0.12, 0.55), 0.75), min(P[1], 0.12), P[2])
    st = _status_colors(P[2], "light")
    light["destructive"] = st["destructive"]
    light["success"] = st["success"]
    light["warning"] = st["warning"]
    light["info"] = st["info"]
    for i, c in enumerate(_chart(P, "light"), 1):
        light[f"chart-{i}"] = c
    light["sidebar"] = (0.975, c_soft * 0.8, nh)
    light["sidebar-foreground"] = ink
    light["sidebar-primary"] = prim
    light["sidebar-primary-foreground"] = light["primary-foreground"]
    light["sidebar-accent"] = light["accent"]
    light["sidebar-accent-foreground"] = ink
    light["sidebar-border"] = light["border"]
    light["sidebar-ring"] = light["ring"]

    # ---------------- escuro
    dark = {}
    dbg = (0.165, c_small * 1.3, nh)
    dfg = (0.965, c_small, nh)
    dark["background"] = dbg
    dark["foreground"] = dfg
    dark["card"] = (0.205, c_small * 1.6, nh)
    dark["card-foreground"] = dfg
    dark["popover"] = dark["card"]
    dark["popover-foreground"] = dfg
    if P[1] < 0.03:
        dprim = (0.92, 0.0, 0.0)
    else:
        dprim = clamp_chroma(min(max(P[0], 0.70), 0.82), P[1], P[2])
    dark["primary"] = dprim
    dark["primary-foreground"] = _fg_for(dprim, (0.18, 0.02 * use_c, nh), dfg)
    dark["secondary"] = (0.27, c_soft, nh)
    dark["secondary-foreground"] = dfg
    dark["muted"] = (0.27, c_soft, nh)
    dark["muted-foreground"] = (0.72, 0.015 * use_c, nh)
    dark["accent"] = (0.29, c_soft * 1.2, nh)
    dark["accent-foreground"] = dfg
    dark["border"] = (0.30, c_soft, nh)
    dark["input"] = (0.34, c_soft, nh)
    dark["ring"] = clamp_chroma(0.60, min(P[1], 0.10), P[2])
    st = _status_colors(P[2], "dark")
    dark["destructive"] = st["destructive"]
    dark["success"] = st["success"]
    dark["warning"] = st["warning"]
    dark["info"] = st["info"]
    for i, c in enumerate(_chart(P, "dark"), 1):
        dark[f"chart-{i}"] = c
    dark["sidebar"] = (0.19, c_small * 1.5, nh)
    dark["sidebar-foreground"] = dfg
    dark["sidebar-primary"] = dprim
    dark["sidebar-primary-foreground"] = dark["primary-foreground"]
    dark["sidebar-accent"] = dark["accent"]
    dark["sidebar-accent-foreground"] = dfg
    dark["sidebar-border"] = dark["border"]
    dark["sidebar-ring"] = dark["ring"]

    # ---------------- ajustes de contraste automáticos
    for mode in (light, dark):
        for fg, bg in PARES:
            if fg == "destructive":
                continue
            if contrast_oklch(mode[fg], mode[bg]) < 4.5:
                mode[fg] = _push_contrast(mode[fg], mode[bg])
        # destrutivo usado como texto sobre o fundo
        if contrast_oklch(mode["destructive"], mode["background"]) < 4.5:
            mode["destructive"] = _push_contrast(mode["destructive"], mode["background"])
        mode["sidebar-primary-foreground"] = mode["primary-foreground"]

    if secondary_hex:
        S = hex_to_oklch(secondary_hex)
        light["accent-brand"] = S
        dark["accent-brand"] = clamp_chroma(min(max(S[0], 0.70), 0.82), S[1], S[2])

    if hue_distance(P[2], 27) < 25 and P[1] >= 0.08:
        notas.append("A cor da marca é próxima do vermelho de erro: o erro foi deslocado para outro "
                     "tom, mas confira se os dois não se confundem.")
    return {"light": light, "dark": dark}, notas


def checar_contraste(tokens):
    linhas = []
    for mode in ("light", "dark"):
        t = tokens[mode]
        for fg, bg in PARES:
            if fg in t and bg in t:
                r = contrast_oklch(t[fg], t[bg])
                linhas.append({"modo": "claro" if mode == "light" else "escuro",
                               "texto": fg, "fundo": bg, "razao": round(r, 2), "ok": r >= 4.5})
    return linhas
