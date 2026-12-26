# Iris Transcode para Linux — Guia do usuário

O Iris Transcode baixa vídeos e áudios da internet (redes sociais, sites de vídeo, links HLS/DASH e muitos outros
sites) e converte arquivos de mídia entre formatos. Tudo roda no seu computador; no pacote para Linux o FFmpeg, o
yt-dlp e um runtime JavaScript (Deno) já vêm incluídos.

**Sumário**

1. [Instalação](#1-instalação)
2. [Visão geral da janela](#2-visão-geral-da-janela)
3. [Baixar](#3-baixar)
4. [Converter](#4-converter)
5. [Fila](#5-fila)
6. [Configurações](#6-configurações)
7. [Fechar e rodar em segundo plano](#7-fechar-e-rodar-em-segundo-plano)
8. [Erros, códigos e log](#8-erros-códigos-e-log)
9. [Perguntas frequentes](#9-perguntas-frequentes)

Outros documentos: [Códigos de erro](ERROS.md) · [Referência do código](API.md) · [Arquitetura](ARCHITECTURE.md) ·
[Formatos suportados](FORMATS.md) · [User guide (English)](USER_GUIDE.md)

---

## 1. Instalação

Sistemas suportados: **Ubuntu 22.04 ou mais novo** e **Debian 12 ou mais novo**, 64 bits (amd64), e derivados
(Linux Mint 21+, Pop!_OS, Zorin OS, elementary OS, MX Linux…). Funciona em sessões X11 e Wayland.

| Sistema | Arquivo | Como instalar |
|---|---|---|
| Ubuntu / Debian | `iris-transcode_<versão>_amd64.deb` | Dê dois cliques no arquivo (Central de Programas) ou, no terminal: `sudo apt install ./iris-transcode_<versão>_amd64.deb` |
| Qualquer distro (portátil) | `IrisTranscode-<versão>-linux-x64.tar.gz` | Extraia e abra `IrisTranscode/IrisTranscode`. Para criar o atalho no menu: `./IrisTranscode/install-portable.sh` |

Depois de instalar pelo `.deb`, abra **Iris Transcode** no menu de aplicativos ou rode `iris-transcode` no terminal.
O programa fica em `/opt/iris-transcode` (o FFmpeg embutido está em `/opt/iris-transcode/bin`).

**Desinstalar:** `sudo apt remove iris-transcode`. Suas configurações em `~/.config/Iris Transcode` são mantidas;
apague essa pasta se quiser remover tudo.

**Vindo do OpenDL?** Na primeira execução as configurações de `~/.config/OpenDL` são copiadas automaticamente.

---

## 2. Visão geral da janela

À esquerda fica a barra de navegação com as quatro telas:

| Tela | Para que serve |
|---|---|
| **Baixar** | Colar um link e baixar o vídeo ou só o áudio. |
| **Converter** | Converter arquivos que já estão no computador. |
| **Fila** | Acompanhar, pausar, retomar, reiniciar e cancelar downloads e conversões. Mostra `Fila (N)` com o número de tarefas ativas. |
| **Configurações** | Pasta de saída, idioma, tema, tarefas simultâneas, comportamento ao fechar, renderização (GPU / CPU), cookies, proxy e log de erros. |

Dicas de interface:

- Campos numéricos têm **setas ▲▼** à direita (também funcionam com a roda do mouse e as setas do teclado).
- Caixas de opção têm um botão **“…”** à direita: clique nele (ou na caixa) para ver as opções.
- Arraste arquivos para qualquer parte da janela para abri-los na tela **Converter**.

---

## 3. Baixar

### Passo a passo

1. Copie o endereço do vídeo no navegador.
2. Clique em **Colar** (ou cole com `Ctrl+V` na caixa de URL).
3. *(Opcional)* Clique em **Analisar** para ver título, duração, miniatura e os formatos disponíveis.
4. Escolha **Vídeo** ou **Apenas áudio** e as opções abaixo.
5. Clique em **Baixar**. A tarefa vai para a **Fila**.

### Analisar é opcional

A análise só serve para mostrar informações e a lista de formatos específicos. Você pode clicar em **Baixar** direto,
sem analisar: o download começa na hora com as opções escolhidas e a Fila mostra o título real assim que ele for
conhecido. Se uma análise estiver demorando, clicar em **Baixar** cancela a análise e baixa assim mesmo. Durante a
análise, o botão vira **Cancelar análise**.

### Modo Vídeo

| Opção | O que faz |
|---|---|
| **Qualidade** | Altura máxima (144p até 8K) ou **Melhor disponível**. Se a resolução escolhida não existir, usa a mais próxima abaixo. |
| **Contêiner** | Formato do arquivo final: Automático (o que o site oferece), MP4, MKV ou WebM. **MP4** sai sempre em H.264 (ou HEVC) + AAC com taxa de quadros constante, pronto para editores de vídeo: na mesma resolução, prefere os streams H.264/AAC do site; se só houver VP9/AV1/Opus, converte depois do download. |
| **Formato específico** | Aparece após **Analisar**: escolhe exatamente um formato da lista do site (substitui a Qualidade). |

### Modo Apenas áudio

| Formato | Opções de qualidade |
|---|---|
| **MP3** | CBR 8–320 kbps ou VBR V0 (melhor) a V9 |
| **WAV** | PCM 8, 16, 24 ou 32 bits inteiro; 32 ou 64 bits float (arquivos acima de 4 GB usam RF64 automaticamente) |
| **AIFF** | PCM 8, 16, 24 ou 32 bits inteiro; 32 ou 64 bits float (AIFF-C) |
| **OGG (Vorbis)** | Qualidade Q-1 a Q10 ou taxa média (ABR) 32–500 kbps |
| **M4A (AAC)** | 32–320 kbps |
| **Opus** | 6–510 kbps (em mono, até 256 kbps; o Opus sempre reproduz a 48 kHz) |
| **FLAC** | 16 ou 24 bits, compressão 0, 5 ou 8 |
| **Original** | Mantém o áudio como o site entrega, sem recodificar |

Também é possível escolher **Taxa de amostragem** (8 kHz a 384 kHz, conforme o formato) e **Canais** (Original,
Estéreo, Mono). No OGG em taxa fixa, se o bitrate não for aceito naquela taxa de amostragem, o mais próximo válido é
usado automaticamente.

### Outras opções

| Opção | O que faz |
|---|---|
| **Legendas** + idiomas | Baixa legendas (ex.: `pt.*,en.*`). **Embutir** coloca a legenda dentro do vídeo. |
| **Miniatura** | Salva e embute a capa (não se aplica a WAV/AIFF). |
| **Metadados** | Grava título, autor, capítulos etc. no arquivo. |
| **Baixar playlist inteira** | Aparece quando o link é (ou contém) uma playlist. |
| **HLS via FFmpeg** | Força o uso do FFmpeg para HLS (o app também tenta esse fallback automaticamente se o downloader nativo falhar). |
| **Converter depois de baixar** | Ao terminar, converte com as configurações atuais da tela Converter. |
| **Salvar em** | Pasta de destino deste download. |
| **Buscar no navegador** | Para players protegidos/dinâmicos: abre a página no navegador escolhido em Configurações (Chrome, Chromium ou Edge instalado no sistema), você dá play e os fluxos de vídeo e áudio detectados aparecem numa lista para baixar (com cookies, cabeçalhos e suas opções da aba Baixar). Anúncios são ignorados. |

### Nome dos arquivos e downloads repetidos

O arquivo recebe o título do vídeo, por exemplo `Meu vídeo.mp4`. Se você baixar o mesmo vídeo de novo para a mesma
pasta, nada é sobrescrito: o novo arquivo recebe um número no final.

```
Meu vídeo.mp4        ← 1º download
Meu vídeo(2).mp4     ← 2º download
Meu vídeo(5).mp4     ← 5º download
```

Playlists são salvas numa pasta nova com o nome da playlist (`Playlist/01 - Título.mp4`); dá para desligar em
**Configurações → Download → Criar uma pasta com o nome da playlist**.

### Posts com imagens, carrosséis e links diretos de imagem

- **Só imagens / URL direta de imagem:** links diretos (`.jpg`, `.png`, `.webp`…) ou posts só com imagens são
  baixados diretamente no formato e na resolução originais ao clicar em **Baixar**.
- **Carrossel (várias mídias):** depois de **Analisar**, aparece a lista *Mídias do post* com miniaturas.
  Marque todas (**Todas**) ou só as que quiser e clique em **Baixar**. Vídeos seguem as opções de qualidade;
  imagens são salvas como estão, numeradas pela posição no post (`Título (2).jpg`).
- Baixando sem analisar, um link que só tem imagens baixa as imagens automaticamente.

---

## 4. Converter

1. Arraste arquivos ou pastas para a lista (ou clique em **Adicionar…**). Selecione um arquivo para ver suas
   informações (resolução, codec, duração). Clique com o botão direito na lista para **Adicionar… / Remover /
   Limpar**; a tecla **Delete** remove os arquivos selecionados. Nomes longos são encurtados no meio (passe o mouse
   para ver o caminho completo).
2. Escolha uma **predefinição** ou ajuste as abas.
3. Escolha a pasta em **Salvar em** (ou marque **Mesma pasta do original**) e clique em **Converter**.

### Tipo de saída

- **Vídeo / Áudio** — um arquivo de mídia.
- **Sequência de imagens** — um arquivo por quadro (PNG, TIFF, EXR, DPX, JPEG...).
- **Imagem** — um único quadro.

Imagens estáticas (JPEG, PNG, TIFF...) não podem ser convertidas em **Vídeo / Áudio** — para elas, escolha
**Imagem** ou **Sequência de imagens**.

### Abas

| Aba | Opções |
|---|---|
| **Formato e vídeo** | Contêiner e extensão, codec de vídeo, perfil, resolução (ou personalizada com Ajustar/Cortar/Esticar), fps, controle de taxa (CRF, VBR, CBR, 2-pass, sem perdas), qualidade/bitrate, velocidade, modelo de cor, croma, profundidade e canal alfa. |
| **Áudio** | Codec, taxa de bits, taxa de amostragem, canais, manter todas as faixas. |
| **Imagem** | Formato, qualidade/compressão, profundidade, alfa, resolução, fps da sequência e primeiro número. |
| **Cor** | Espaço de cor (Rec.709, Rec.2020, DCI-P3, sRGB), níveis (Limited/Full) e conversão HDR → SDR. |

Opções que não combinam com o formato ficam ocultas ou desativadas, e codecs que o FFmpeg instalado não tem ficam em
cinza. Problemas aparecem em texto amarelo abaixo das abas antes de você converter.

### Predefinições: salvar, importar e exportar (XML)

A caixa **Predefinições…** lista as predefinições prontas e, abaixo, as suas (marcadas com ★). O botão **“…”** ao lado
oferece:

| Ação | O que faz |
|---|---|
| **Salvar configuração atual como predefinição…** | Pede um nome e guarda as opções atuais (um nome repetido substitui a anterior). |
| **Importar predefinições (XML)…** | Lê um arquivo `.xml` e adiciona as predefinições (nomes iguais são substituídos). |
| **Exportar predefinições (XML)…** | Salva todas as suas predefinições num `.xml` para backup ou para outro computador. Sem nenhuma salva, exporta a configuração atual. |
| **Excluir predefinição salva…** | Remove uma das suas predefinições. |

Formato do arquivo (pode ser editado à mão; opções ausentes ficam no padrão e nomes desconhecidos são ignorados):

```xml
<?xml version="1.0" encoding="utf-8"?>
<IrisTranscodePresets version="1">
  <Preset name="YouTube 1080p" description="MP4 · h264 · aac">
    <Setting name="container" type="str">mp4</Setting>
    <Setting name="video_codec" type="str">h264</Setting>
    <Setting name="resolution" type="str">1080p</Setting>
    <Setting name="quality" type="int">21</Setting>
    <Setting name="audio_codec" type="str">aac</Setting>
    <Setting name="alpha" type="bool">false</Setting>
  </Preset>
</IrisTranscodePresets>
```

---

## 5. Fila

Cada linha mostra tipo, título, estado, progresso, **velocidade** (MB/s no download; quadros por segundo — fps —
na conversão de vídeo; MB/s na de áudio) e **codificador** (para que formato/codec a tarefa está gerando, ex.:
`H.264 + AAC-LC 192 kbps · MP4` ou `MP3 · CBR 320 kbps`). **Dois cliques** num item concluído
reproduz o arquivo; num item com erro mostram o erro completo.

### Botão direito do mouse

| Ação | O que faz |
|---|---|
| **▶ Play** | Abre o arquivo no player padrão do sistema. |
| **Mostrar na pasta** | Abre o gerenciador de arquivos (Nautilus, Dolphin, Nemo…) com o arquivo selecionado. |
| **Pausar / Retomar** | Uma única entrada que muda conforme o estado: em tarefas ativas aparece **Pausar**; em tarefas pausadas, **Retomar**. Uma tarefa pausada que ainda não começou fica aguardando na fila. |
| **Reiniciar** | Começa a tarefa de novo (se estiver rodando, ela é interrompida e recolocada na fila). |
| **Cancelar** | Interrompe a tarefa (numa conversão, o arquivo incompleto é apagado). |
| **Limpar** | Remove da lista tarefas já finalizadas. |

É possível selecionar várias linhas (`Ctrl`/`Shift` + clique) e aplicar a ação a todas.

Botões acima da lista: **Cancelar selecionado**, **Mostrar arquivo**, **Limpar erros** (remove só as que falharam) e
**Limpar concluídos** (remove as concluídas e canceladas).

**Como funciona a pausa:** nos downloads, a transferência fica parada até você retomar (pausas muito longas podem fazer
o site encerrar a conexão; ao retomar, o download continua de onde parou ou refaz o trecho). Nas conversões, o FFmpeg é
congelado e continua exatamente do mesmo ponto.

---

## 6. Configurações

### Geral

| Opção | Padrão | O que faz |
|---|---|---|
| **Pasta de saída padrão** | pasta **Downloads** do usuário | Onde downloads e conversões são salvos. O botão **Downloads** volta ao padrão. |
| **Idioma** | idioma do sistema | Português (Brasil), English ou Español. Aplica na hora, sem reiniciar. |
| **Tema** | Claro | Claro ou Escuro. O botão no pé da barra lateral também troca o tema e já salva a escolha; **Restaurar padrão** volta ao claro. |
| **Tarefas simultâneas** | 4 | Quantos downloads/conversões rodam ao mesmo tempo. **0 = sem limite**. |
| **Ao fechar a janela** | Perguntar | Perguntar, Minimizar para a bandeja ou Sair (veja a seção 7). |

### Renderização

Escolhe onde o vídeo é **codificado**: na placa de vídeo (GPU), muito mais rápida, ou no processador (CPU). A
decodificação e todos os filtros (redimensionar, cor, tone mapping, desentrelaçar) continuam na CPU, então todas as
opções funcionam igual nos três modos.

| Opção | Padrão | O que faz |
|---|---|---|
| **Codificar vídeo com** | Automático | **Automático**: usa a GPU quando ela gera exatamente o formato pedido (H.264, HEVC ou AV1 em 4:2:0) e a CPU nos demais casos e nas velocidades *Lento* e *Muito lento*. **GPU**: usa a GPU sempre que possível, em qualquer velocidade. **CPU**: tudo no processador (máxima compatibilidade e compressão, mais lento). |
| **Codificador de GPU** | Melhor disponível | Qual codificador de GPU usar quando o computador tem mais de um (ex.: placa integrada e dedicada). A lista mostra só os que funcionam neste computador. |
| **Detectar novamente** | — | Testa de novo os codificadores de GPU. Use depois de instalar ou atualizar o driver de vídeo. |

Como funciona:

- Na primeira abertura o Iris Transcode faz uma codificação-teste de poucos quadros com cada codificador de GPU e
  guarda o resultado; o teste só se repete quando o driver de vídeo ou o FFmpeg mudam. Abaixo das opções aparecem a
  placa de vídeo e os codificadores que funcionam. Sem nenhum, a opção **GPU** fica desativada e tudo é feito na CPU.
- A GPU **nunca reduz a qualidade pedida**: 4:2:2, 4:4:4, canal alfa, sem perdas, 2 passagens, saída entrelaçada,
  10-bit sem suporte da placa e formatos profissionais (ProRes, DNxHR…) são codificados na CPU. No modo **GPU** um
  aviso explica o motivo.
- Se a GPU falhar durante uma tarefa (erro de driver, codificador ocupado), a tarefa é **refeita na CPU**
  automaticamente. A fila mostra quando a GPU está em uso (ex.: *Convertendo (GPU · …)*).
- Também vale para os downloads: a conversão para H.264 compatível com editores de vídeo usa a GPU quando disponível.
- Configurações → **Salvar** aplica a escolha; tarefas que ainda estão na fila usam a escolha nova.

- **Linux:** a GPU é usada pela VA-API (placas integradas e dedicadas com driver aberto) ou pelos codificadores das
  próprias fabricantes, quando o driver delas está instalado. Seu usuário precisa ter acesso a `/dev/dri/renderD*`
  (grupo `render`, padrão nas distribuições desktop).

### Download

| Opção | O que faz |
|---|---|
| **Cookies do navegador** | Usa o login do seu navegador para baixar conteúdo que exige conta (vídeos privados, restrição de idade). |
| **Arquivo de cookies** | Alternativa: um `cookies.txt` no formato Netscape. |
| **Proxy** | `http://host:porta` ou `socks5://host:porta`. |
| **Limite de velocidade** | Ex.: `2M` = 2 MB/s. Vazio = sem limite. |
| **Fragmentos paralelos** | Quantos pedaços de um vídeo HLS/DASH são baixados ao mesmo tempo. |
| **Navegador do “Buscar no navegador”** | Automático (o primeiro encontrado), Google Chrome, Chromium ou Microsoft Edge. O Chromium em snap (Ubuntu) é suportado. |
| **Criar uma pasta com o nome da playlist** | Ligado: cada playlist vai para uma pasta nova com o nome dela. |

### Log de erros

| Opção | O que faz |
|---|---|
| **Salvar log de erros em TXT** | Quando marcado, cada erro é anotado em `IrisTranscode-erros.txt`. Desmarcado por padrão. |
| **Pasta do log** | Onde o arquivo fica (padrão: pasta Downloads). **Abrir log** abre o arquivo. |

Clique em **Salvar** para aplicar.

---

## 7. Fechar e rodar em segundo plano

Ao fechar a janela, o Iris Transcode pergunta:

- **Minimizar (segundo plano)** — a janela some, mas o programa continua baixando/convertendo. Um ícone fica na
  bandeja do sistema (perto do relógio): clique nele para abrir; com o botão direito há **Abrir**, **Ver fila** e
  **Sair**. Você recebe uma notificação quando cada tarefa termina ou falha.

  No **GNOME** (padrão do Ubuntu e do Debian) a bandeja depende da extensão *AppIndicator* — já ativada no Ubuntu;
  no Debian instale `gnome-shell-extension-appindicator`. KDE Plasma, Cinnamon, MATE, Xfce e Budgie têm bandeja
  nativa. Sem bandeja disponível, fechar a janela encerra o programa.
- **Sair** — encerra o programa (tarefas em andamento são canceladas).
- **Cancelar** — volta para a janela.

Marque **Lembrar minha escolha** para não perguntar de novo; para mudar depois, use Configurações → **Ao fechar a
janela**.

---

## 8. Erros, códigos e log

Toda falha mostra um código, a mensagem e a possível causa, por exemplo:

```
[DL-108] Acesso negado pelo site (403).
Possível causa: O site bloqueia downloads sem login ou fora do navegador. Tente com cookies do navegador ou “Buscar no navegador”.

Detalhe técnico: ERROR: unable to download video data: HTTP Error 403: Forbidden
```

Na Fila, a coluna *Estado* mostra `Erro DL-108`; passe o mouse ou dê dois cliques para ver tudo. A lista completa de
códigos está em [ERROS.md](ERROS.md).

Com o log ativado, cada erro grava um bloco assim no TXT:

```
===== 2026-12-01 14:03:22 =====
Título: Meu vídeo
Link: https://www.youtube.com/watch?v=...
Tipo: Download
Minutagem: duração 01:23:45 · erro em ~00:35:10 (42%)
Início: 2026-12-01 14:01:00
Erro: 2026-12-01 14:03:22
Código: DL-108
Mensagem: Acesso negado pelo site (403).
Possível causa: O site bloqueia downloads sem login ...
Detalhe técnico: ERROR: unable to download video data: HTTP Error 403: Forbidden
```

*Minutagem* traz a duração da mídia e o ponto aproximado em que o erro ocorreu (calculado pelo progresso).

---

## 9. Perguntas frequentes

**A análise demora.** Ela é opcional: clique em **Baixar** direto.

**“Este conteúdo exige login” (DL-101) / restrição de idade (DL-111).** Em Configurações → Download escolha os cookies
do navegador em que você está logado no site (Firefox funciona direto; navegadores baseados em Chromium usam o
chaveiro da sessão — GNOME Keyring ou KWallet — para liberar os cookies). Se falhar, use um `cookies.txt`.

**O site não é suportado (DL-105).** Use **Buscar no navegador** e dê play no vídeo.

**Conteúdo com DRM (DL-103).** Serviços de streaming por assinatura são criptografados e não podem ser baixados.

**Onde ficam as configurações?** Em `~/.config/Iris Transcode/config.json` (ou `$XDG_CONFIG_HOME`). Apagar o
arquivo volta tudo ao padrão. O log de erros inesperados fica em `~/.config/Iris Transcode/iris_transcode.log`.

**A janela não abre / abre em branco.** Rode `iris-transcode` no terminal para ver a mensagem. Em sessões Wayland com
problemas de driver, force o X11: `QT_QPA_PLATFORM=xcb iris-transcode`. Para um diagnóstico sem janela:
`iris-transcode --self-test`.

**A pasta Downloads é outra.** A pasta padrão segue o `xdg-user-dirs` (por exemplo
`~/Transferências` ou `~/Downloads`); mude em Configurações → Pasta de saída.
