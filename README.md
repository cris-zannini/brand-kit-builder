# brand-kit-do-logo

Skill do Claude Code que monta um **brand kit completo a partir de um único arquivo de logo**.
Para quem já tem a marca pronta, mas nunca teve um manual.

Você entrega o logo (SVG, PNG ou JPG) e o nome da marca. A skill:

- extrai as cores do logo (HEX, RGB, OKLCH, CMYK) e escolhe a principal pela área que ocupa;
- gera uma paleta completa para telas, modo claro e escuro, com contraste WCAG AA verificado;
- cria as versões negativa e de uma cor do logo;
- propõe área de proteção, tamanho mínimo, usos proibidos, tipografia, forma e aplicações;
- **mostra no próprio kit o que falta e o que está inconsistente**, com o que fazer.

## O que sai

| Arquivo | Para quê |
|---|---|
| `brandkit.html` | O brand kit visual. Um arquivo só, abre offline, com o botão **Exportar PDF** no topo. |
| `BRAND.md` | O mesmo conteúdo em texto, para pessoas e agentes de IA. |
| `tokens.css` | Variáveis de cor no padrão do shadcn/ui (`:root` e `.dark`), prontas para o código. |
| `assets/` | O logo original e as versões geradas. |
| `brand.json` | Os dados do kit, editáveis. |

Cada item do kit tem um selo: **✓ Identificado** (veio do logo), **◆ Sugerido** (proposta para
aprovar), **○ Pendente** (um logo não traz essa informação) ou **! Atenção** (inconsistência).

Veja um exemplo pronto em [exemplo/brand-kit-nuvem/brandkit.html](exemplo/brand-kit-nuvem/brandkit.html)
(baixe e abra no navegador), gerado a partir de [exemplo/nuvem-logo.svg](exemplo/nuvem-logo.svg).

## Instalar

```bash
git clone https://github.com/cris-zannini/brand-kit-do-logo ~/.claude/skills/brand-kit-do-logo
```

Precisa de Python 3.9 ou mais novo. Para logos PNG ou JPG, instale também o Pillow:

```bash
python3 -m pip install --user pillow
```

## Usar

No Claude Code, envie o logo e peça, por exemplo:

> Monta o brand kit da marca Nuvem a partir deste logo: ~/Desktop/logo.svg

O Claude analisa o arquivo, olha o logo e as versões geradas, completa o que dá para deduzir,
monta o kit e diz o que ficou pendente. Responda às pendências na conversa e ele atualiza o kit.

Também dá para usar os scripts sem o Claude:

```bash
python3 scripts/brandkit.py iniciar logo.svg --nome "Nuvem" --saida brand-kit-nuvem
python3 scripts/brandkit.py montar brand-kit-nuvem
```

## Junto com o design-system-starter

O `tokens.css` usa os mesmos nomes de variável do shadcn/ui. Para levar a marca para um site ou
app, use com o [design-system-starter](https://github.com/cris-zannini/design-system-starter) e
a skill `design-system-nova-marca`: cole as variáveis em `app/globals.css` ou peça ao Claude para
aplicar a marca a partir do `BRAND.md`.

## Limites

- CMYK é conversão automática: valide com a gráfica. Pantone fica pendente.
- De PNG ou JPG não sai um vetor: o kit pede o arquivo vetorial.
- Nas versões de uma cor, formas de cores diferentes sobrepostas viram uma mancha só. O Claude
  confere e avisa quando isso acontece.

## Créditos e licença

Criado por **Cristiano Zannini**. Licença [MIT](LICENSE): pode usar, copiar, modificar e
distribuir, inclusive comercialmente, mantendo o aviso de copyright.
