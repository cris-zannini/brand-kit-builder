# brand-kit-builder

Criado por **Cristiano Zannini** · [github.com/cris-zannini](https://github.com/cris-zannini) · Licença MIT

Skill do Claude Code que monta um **manual de marca a partir de um único arquivo de logo**.
Para quem já tem a marca pronta, mas nunca teve um manual.

Você entrega o logo (SVG, PNG ou JPG) e o nome da marca. A skill gera um manual de **13 páginas
A4 deitadas**, pronto para PDF:

| Página | Conteúdo |
|---|---|
| Capa | Logo sobre a cor da marca, versão e ano |
| 01 Sumário | Índice com as páginas |
| 02 A Marca | Quem somos, propósito, tagline e pilares |
| 03 Logo Principal | A assinatura oficial e os usos preferenciais |
| 04 Versões da Logo | Negativa, uma cor e símbolo |
| 05 Área de Proteção | Respiro mínimo e tamanho mínimo |
| 06 Usos Incorretos | Seis exemplos do que não fazer, aplicados ao próprio logo |
| 07 Paleta de Cores | Cor principal e secundárias (HEX, RGB, CMYK, Pantone) e proporção |
| 08 Tipografia | Fonte da logomarca e fonte de texto, com amostras |
| 09 Estilo Visual | Linguagem gráfica, composição, tratamento de cor e o que evitar |
| 10 Aplicações | Onde a marca aparece no dia a dia |
| 11 Voz e Tom | Atributos da voz, "diga" e "não diga" |
| Contracapa | Logo, tagline e contato |

Antes de montar, o Claude faz duas perguntas:

1. **A marca tem um site?** Se tiver, ele lê o site e preenche "A Marca" e "Voz e Tom" com os
   textos da própria marca.
2. **Qual tipografia a marca usa?** Ele confere no Google Fonts e, se não achar, pesquisa na
   internet e pede os arquivos da fonte (`.ttf`, `.otf`, `.woff2`), que ficam embutidos no manual.

Logo em PNG ou JPG com fundo sólido (como os exportados do Canva)? A skill tira o fundo sozinha
e gera as versões negativa e de uma cor.

O que o logo não diz (quem é a marca, propósito, voz) aparece no manual como uma caixa
tracejada **"A definir"**, com a explicação do que falta. O Claude faz poucas perguntas no fim e
completa o manual com as respostas. Problemas encontrados no logo (fundo não transparente, cores
quase iguais, versões que perdem detalhes) ficam no botão **Revisão**, que só aparece na tela.

## O que sai

| Arquivo | Para quê |
|---|---|
| `manual-de-marca.pdf` | O manual pronto. Gerado automaticamente se houver Chrome ou Edge instalado. |
| `manual-de-marca.html` | O mesmo manual, um arquivo só, com os botões **Exportar PDF** e **Revisão**. |
| `assets/` | O logo original e as versões geradas. |
| `brand.json` | Os textos e dados do manual, editáveis. |

Veja um exemplo pronto em [exemplo/manual-nuvem/manual-de-marca.pdf](exemplo/manual-nuvem/manual-de-marca.pdf),
gerado a partir de [exemplo/nuvem-logo.svg](exemplo/nuvem-logo.svg) (marca fictícia).

## Instalar

```bash
git clone https://github.com/cris-zannini/brand-kit-builder ~/.claude/skills/brand-kit-builder
```

Precisa de Python 3.9 ou mais novo. Para logos PNG ou JPG, instale também o Pillow e o numpy
(o numpy tira o fundo do logo):

```bash
python3 -m pip install --user pillow numpy
```

## Usar

No Claude Code, envie o logo e peça, por exemplo:

> Monta o manual de marca da Nuvem a partir deste logo: ~/Desktop/logo.svg

O Claude analisa o arquivo, olha o logo e as versões geradas, completa cores, fontes, estilo e
aplicações, gera o PDF, confere página por página e faz as perguntas que faltam. Responda na
conversa e ele atualiza o manual.

Também dá para usar os scripts sem o Claude:

```bash
python3 scripts/brandkit.py iniciar logo.svg --nome "Nuvem" --saida manual-nuvem
python3 scripts/brandkit.py fonte "Poppins"      # está no Google Fonts?
# edite manual-nuvem/brand.json
python3 scripts/brandkit.py montar manual-nuvem
```

## E o design system?

Este manual é para pessoas: designers, gráficas, quem faz posts. Tokens de interface (variáveis
CSS, modo escuro, componentes) ficam no
[design-system-starter](https://github.com/cris-zannini/design-system-starter), com a skill
`design-system-nova-marca`, que pode partir das cores deste manual.

## Limites

- CMYK é conversão automática: valide com a gráfica. Pantone fica "a definir".
- De PNG ou JPG não sai um vetor: o manual pede o arquivo vetorial.
- O fundo é tirado por cor: funciona em fundo liso ou com leve degradê, não em foto ou textura.
- Nas versões de uma cor, formas de cores diferentes sobrepostas viram uma mancha só. O Claude
  confere e avisa quando isso acontece.

## Créditos e licença

Criado por **Cristiano Zannini**. Licença [MIT](LICENSE): pode usar, copiar, modificar e
distribuir, inclusive comercialmente, mantendo o aviso de copyright.
