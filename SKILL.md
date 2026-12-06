---
name: brand-kit-builder
description: Monta um manual de marca de 13 páginas (A4 deitado, pronto para PDF) a partir de UM único arquivo de logo (SVG, PNG ou JPG), para quem já tem a marca pronta mas nenhum manual. Extrai as cores, gera as versões do logo, regras de uso, paleta, tipografia, estilo visual, aplicações e voz, e marca visualmente o que ainda falta definir. Entrega manual-de-marca.html (com botão Exportar PDF) e manual-de-marca.pdf. Use quando a pessoa disser "tenho só o logo", "monta o manual da marca / brand kit / guia de marca a partir deste logo", ou enviar um logo pedindo identidade visual organizada. Tokens e componentes de interface ficam fora: são da skill design-system-nova-marca.
license: MIT
metadata:
  author: Cristiano Zannini
---

# Manual de marca a partir do logo

A pessoa tem uma marca pronta, mas só um arquivo de logo. Esta skill tira do logo tudo o que ele
pode dar, propõe o que dá para propor e deixa **claro e visível** o que ainda falta. Não invente
o que um logo não diz (quem é a marca, propósito, valores, voz): isso vem da pessoa.

Responda à pessoa na língua dela. O manual é em português do Brasil.

## O manual (sempre a mesma estrutura)

13 páginas A4 deitadas: **capa**, depois **01 Sumário**, **02 A Marca** (quem somos,
propósito, tagline, pilares), **03 Logo Principal**, **04 Versões da Logo**, **05 Área de
Proteção**, **06 Usos Incorretos**, **07 Paleta de Cores**, **08 Tipografia**, **09 Estilo
Visual**, **10 Aplicações** e **11 Voz e Tom**, e por fim a **contracapa**. Cada página tem
cabeçalho, número grande na cor da marca e rodapé com a paginação.

Tokens de interface (variáveis CSS, modo escuro, componentes) **não** entram aqui: são da
skill `design-system-nova-marca`, que pode usar as cores deste manual como ponto de partida.

## Os quatro status

Todo item do `brand.json` tem um status:

| Status | Quando usar | No manual |
|---|---|---|
| `identificado` | Veio do logo ou da própria pessoa | aparece normal |
| `sugerido` | Proposto por você | aparece normal; na tela ganha a etiqueta azul "sugestão" (não sai no PDF) |
| `pendente` | Falta a informação | caixa tracejada "A definir" (sai no PDF, de propósito) |
| `atencao` | Problema encontrado | etiqueta "atenção" na tela + item na lista de **Revisão** (não sai no PDF) |

Nunca marque como `identificado` o que você deduziu: isso é `sugerido`.

## Fluxo

### 1. Receber o logo e fazer as duas perguntas

Peça o **arquivo do logo** e o **nome da marca**, e faça estas duas perguntas, numa mensagem só:

1. **A marca tem um site?** Se tiver, mande o endereço.
2. **Qual tipografia a marca usa?** O nome da fonte do logo e, se souber, a dos textos.

Se a pessoa já disse alguma dessas coisas, não pergunte de novo. Responder "não tem" ou "não sei"
é uma resposta válida: siga em frente.

Pasta de saída: `manual-<nome-em-minúsculas>/` ao lado do logo (ou onde a pessoa pedir).

### 2. Analisar

```bash
python3 <pasta-da-skill>/scripts/brandkit.py iniciar <logo> --nome "Nome da Marca" --saida <pasta>
```

Opcionais: `--primaria "#hex"` e `--secundaria "#hex"` quando a pessoa disser as cores oficiais,
ou quando você vir que a escolha automática (cor colorida de maior área) não é a cor que
representa a marca.

- SVG funciona só com Python 3.9+ e a biblioteca padrão.
- PNG/JPG precisam do Pillow, e para tirar o fundo, do numpy. Se faltar:
  `python3 -m pip install --user pillow numpy`.

**Logo com fundo sólido** (PNG sem transparência ou JPG, como um logo exportado do Canva): o
comando tira o fundo sozinho, recorta as margens e grava `assets/logo-original.png`
transparente (o arquivo enviado fica em `assets/logo-enviado.*`). Assim as versões negativa e
de uma cor também são geradas. Abra com Read o `logo-original.png` e uma versão sobre fundo
escuro para conferir. O modo padrão (`--fundo auto`) tira toda cor igual à do fundo, inclusive o
miolo das letras. Se o logo tiver **partes da mesma cor do fundo** que precisam ficar (letras
brancas dentro de uma forma colorida, num logo de fundo branco), rode de novo com
`--fundo conectado`, que só tira o fundo ligado às bordas. `--fundo manter` não mexe no fundo.

O comando grava `<pasta>/brand.json` e `<pasta>/assets/` e imprime um resumo.

### 2a. Se a marca tem site: ler o site

Leia a página inicial e a página "sobre" (ou "quem somos", "nossa história") com a ferramenta
de busca/leitura da web. Use o texto do site, não invente:

- `marca.quem_somos` e `marca.proposito`: resuma com as palavras do site (missão, "sobre").
  Status `identificado`, nota `Fonte: <endereço>`.
- `marca.tagline`: o slogan que aparece no site, se houver (`identificado`).
- `marca.pilares`: se o site lista valores, use-os (`identificado`); senão, deduza 4 ou 5 do
  texto (`sugerido`).
- `voz.atributos`: 4 palavras que descrevem como o site escreve, cada uma com uma frase
  (`sugerido`).
- `voz.diga`: 4 ou 5 frases **copiadas do site** que soam como a marca (`identificado`).
- `voz.nao_diga`: 4 ou 5 frases no tom oposto, que a marca não usaria (`sugerido`).
- Dica: a fonte de texto do site (veja o CSS ou os links do Google Fonts) é uma boa candidata
  para `tipografia.texto` (`sugerido`).

Sem site: esses campos ficam `pendente` e viram perguntas no passo 6.

### 2b. Tipografia: procurar a fonte

Para cada fonte que a pessoa disser, confira primeiro no Google Fonts:

```bash
python3 <pasta-da-skill>/scripts/brandkit.py fonte "Nome da Fonte"
```

- **Está no Google Fonts:** use o JSON que o comando imprime (`google_fonts: true`); o manual
  carrega a fonte e mostra as amostras com ela. Status `identificado` (veio da pessoa).
- **Não está:** pesquise na internet o nome da fonte para saber quem a distribui (fundição,
  Adobe Fonts, sites de fontes) e confirmar o nome exato. Diga à pessoa o que encontrou e
  **peça os arquivos da fonte** (`.ttf`, `.otf` ou `.woff2`, um por peso). Não baixe fontes por
  conta própria. Quando ela enviar, copie para `<pasta>/assets/fontes/` e preencha:
  ```json
  {"familia": "Nome", "google_fonts": false, "descricao": "...",
   "arquivos": [{"arquivo": "assets/fontes/Nome-Bold.otf", "peso": 700}]}
  ```
  O `montar` embute os arquivos no manual. Se ela não tiver os arquivos, mantenha o nome
  (`identificado`) e avise que as amostras sairão com uma fonte substituta.
- **A pessoa não sabe a fonte:** faça como no caso sem informação: tente reconhecer pelo
  desenho das letras (`sugerido`, nota "identificação visual, a confirmar"); se não tiver
  confiança, deixe `pendente` e cite na nota 2 ou 3 fontes parecidas do Google Fonts.

### 3. Olhar e completar o brand.json (obrigatório)

O script mede; você vê. Abra com Read o logo e cada arquivo em `<pasta>/assets/` (SVG que não
aparece: `qlmanage -t -s 600 -o <tmp> arquivo.svg` no macOS, ou `cairosvg`). Depois edite o
`brand.json` (JSON válido, sem apagar chaves):

- **Cores** (`cores`): apague das `secundarias` as cores que são só serrilhado, sombra ou fundo
  do arquivo. Acrescente cores pequenas mas reais (um detalhe amarelo, por exemplo). Dê **nomes
  de marca** a todas (ex.: "Rosa Algodão", "Azul Nuvem") e uma `descricao` para a principal.
  Ajuste `proporcao` (soma 100) ao peso que cada cor deve ter nas peças. Pantone fica `null`
  até alguém consultar um catálogo.
- **Versões** (`logo.versoes`): formas de cores diferentes que se sobrepõem viram uma mancha só
  na negativa e na de uma cor. Se acontecer, status `atencao` e a `nota` diz o que sumiu. Se o
  logo tiver um símbolo separável, recorte-o em `assets/logo-simbolo.svg` (ou `.png`), confira
  com Read e preencha a versão `simbolo` (`arquivo`, status `sugerido`).
- **Capa** (`capa`): `fundo` é a cor de fundo da capa e da contracapa (padrão: a principal);
  `logo` é o id da versão mostrada. Confira se o logo continua legível sobre esse fundo (nenhuma
  parte dele pode ter a mesma cor do fundo); se não, troque o fundo ou a versão.
- **Tagline** (`marca.tagline`): se estiver escrita no logo, preencha com status `identificado`.
- **Tipografia**: se o passo 2b deixou algo sem preencher, complete `descricao` e `pesos`.
- **Estilo visual** (`estilo_visual`): descreva o que você vê no logo (traço, formas, cores) em
  linguagem, composição e tratamento de cor, e o que evitar. Status `sugerido`.
- **Logo principal e aplicações**: adapte `usos_preferenciais` e `aplicacoes` ao tipo de
  negócio (uma doceria usa embalagem e cardápio; um app usa ícone e loja). Em cada aplicação,
  `versao` é o id da versão mostrada. Status `sugerido`.
- **Problemas que você enxergar** (logo cortado, serrilhado, fundo sujo, letra ilegível pequena,
  logo que parece modelo pronto do Canva, cores quase iguais): acrescente em `pendencias_extras`:
  ```json
  {"secao": "Logo", "item": "Título curto", "tipo": "atencao",
   "descricao": "O que está errado.", "como_resolver": "O que fazer."}
  ```

**Sem site, não preencha** `marca.quem_somos`, `marca.proposito`, `marca.pilares` nem `voz`
por conta própria: ficam `pendente` até a pessoa responder (passo 6).

### 4. Montar

```bash
python3 <pasta-da-skill>/scripts/brandkit.py montar <pasta>
```

Gera `manual-de-marca.html` (arquivo único, imagens embutidas, botão **Exportar PDF** e botão
**Revisão** na barra do topo) e, se houver Chrome ou Edge instalado, `manual-de-marca.pdf`.
Sem navegador: use `--sem-pdf` e a pessoa exporta pelo botão.

### 5. Conferir o PDF (obrigatório)

Leia o `manual-de-marca.pdf` com Read (todas as 13 páginas). Confira:

- nenhum texto cortado no fim da página (as páginas têm altura fixa: texto longo demais some);
  se cortar, encurte o texto no `brand.json` e monte de novo;
- logo legível na capa e na contracapa;
- fontes do Google aparecendo nas amostras de tipografia;
- versões e símbolo corretos sobre seus fundos.

### 6. Entregar e completar

Diga à pessoa, em poucas linhas:

1. onde estão o `manual-de-marca.pdf` e o `manual-de-marca.html` (o botão **Exportar PDF** gera
   o PDF de novo; no diálogo, "Salvar como PDF");
2. os itens de **atenção**, um por linha, com o que fazer;
3. o que ainda está "a definir". Se não havia site, pergunte, numa mensagem só:
   - O que a marca faz e para quem? (vira "Quem somos")
   - Por que ela existe, o que quer mudar? (vira "Propósito")
   - 3 a 5 palavras que descrevem a personalidade da marca (viram "Pilares" e "Voz")

Com as respostas: escreva quem somos e propósito com as palavras dela (`identificado`); a
partir das palavras de personalidade, redija os pilares, os 4 atributos de voz e as listas
"diga" / "não diga" (`sugerido`, para ela aprovar). Rode `montar` de novo e confira o PDF.

## Limites honestos

- **CMYK** é conversão automática (o manual mostra "aprox."): a gráfica deve validar com prova de cor.
- **Pantone** não se calcula; fica "a definir" até alguém consultar um catálogo.
- **Logo raster** (PNG/JPG) não vira vetor: o manual marca a falta do vetor. O fundo sólido é
  tirado por cor: funciona bem em fundo liso ou com leve degradê, mas não em foto ou textura.
  Bordas podem ficar levemente serrilhadas; o ideal continua sendo o arquivo original.
- **Fontes enviadas** ficam embutidas só no manual. Confira se a licença da fonte permite.
- **Gradientes** viram cor chapada nas versões negativa e de uma cor.
