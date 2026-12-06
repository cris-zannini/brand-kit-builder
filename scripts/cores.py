"""Funções de cor: hex <-> OKLCH, CMYK, contraste WCAG.

Parte da skill brand-kit-builder, de Cristiano Zannini (licença MIT).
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


# ---------------------------------------------------------------- uso no manual


def texto_sobre(fundo, claro="#FFFFFF", escuro="#1A1A1A"):
    """Cor de texto (branco ou quase preto) com mais contraste sobre o fundo."""
    return claro if contrast_hex(claro, fundo) >= contrast_hex(escuro, fundo) else escuro


def escurecer_para_contraste(cor, fundo="#FFFFFF", alvo=4.5):
    """Mesma matiz, mais escura, até ter o contraste pedido sobre o fundo (para títulos)."""
    L, C, H = hex_to_oklch(cor)
    while contrast_hex(oklch_to_hex(L, C, H), fundo) < alvo and L > 0.05:
        L -= 0.01
    return oklch_to_hex(L, C, H)
