# Códigos de erro

> Gerado por `python scripts/gen_docs.py` a partir de `core/errors.py` — não edite à mão.

Toda falha mostra `[CÓDIGO] mensagem`, a **possível causa** e o detalhe técnico original. O código também
aparece na coluna *Estado* da Fila (ex.: `Erro DL-108`) e no log de erros em TXT (Configurações → Log de erros).

| Família | Significado |
|---|---|
| `DL` | download / site (yt-dlp) |
| `NET` | rede / conexão |
| `FF` | FFmpeg / conversão |
| `CV` | configuração de conversão ou arquivo de origem |
| `IO` | disco / arquivos / permissões |
| `GEN` | erro inesperado |

## Português

| Código | Mensagem | Possível causa / o que fazer |
|---|---|---|
| `CV-301` | Configuração inválida. | Revise as opções de conversão destacadas. |
| `CV-302` | Não foi possível ler o arquivo de origem. | O arquivo está corrompido, incompleto (download interrompido) ou não é um arquivo de mídia. |
| `DL-100` | Falha no download. | Veja o detalhe técnico; tente analisar o link de novo ou usar “Buscar no navegador”. |
| `DL-101` | Este conteúdo exige login. | Em Configurações → Download, escolha em “Cookies do navegador” o navegador em que você está logado no site e tente de novo. |
| `DL-102` | Vídeo privado. | Só pode ser baixado com cookies de uma conta que tenha acesso ao vídeo. |
| `DL-103` | Conteúdo protegido por DRM. | O vídeo é criptografado pelo site (Netflix, Prime, Disney+ etc.) e não pode ser baixado. |
| `DL-104` | Nenhum vídeo encontrado neste link. | O post pode ter só imagem ou texto. Se o vídeo aparece no navegador, use “Buscar no navegador”. |
| `DL-105` | Site não suportado diretamente. | Use “Buscar no navegador” para capturar o vídeo do player da página. |
| `DL-106` | Vídeo bloqueado na sua região. | O site só libera o vídeo para outros países. Um proxy em Configurações → Download pode resolver. |
| `DL-107` | Link não encontrado (404). | O endereço está errado ou o conteúdo foi removido. |
| `DL-108` | Acesso negado pelo site (403). | O site bloqueia downloads sem login ou fora do navegador. Tente com cookies do navegador ou “Buscar no navegador”. |
| `DL-110` | O site limitou as requisições (429). | Muitos downloads seguidos do mesmo endereço. Espere alguns minutos ou reduza as tarefas simultâneas. |
| `DL-111` | Conteúdo com restrição de idade. | O site exige uma conta maior de idade. Em Configurações → Download, escolha os cookies do navegador em que você está logado. |
| `DL-112` | O formato escolhido não está disponível. | Escolha “Automático” em Formato específico ou outra qualidade e tente de novo. |
| `DL-113` | Vídeo indisponível ou removido. | O vídeo foi apagado, ficou privado ou a gravação da live ainda não foi disponibilizada. |
| `DL-114` | A transmissão ainda não começou. | Tente novamente quando a live ou estreia estiver no ar. |
| `DL-116` | Endereço inválido. | Confira se o link foi copiado inteiro, começando por https://. |
| `DL-117` | O navegador está aberto e bloqueou a leitura dos cookies. | Feche completamente o navegador escolhido em Configurações → Download (incluindo na bandeja do sistema) e tente de novo, ou use Firefox, um arquivo cookies.txt ou “Buscar no navegador”. |
| `DL-118` | O navegador bloqueou a leitura dos cookies (criptografia do Windows). | Versões recentes do Chrome e Edge impedem a leitura direta de cookies no Windows. Em Configurações → Download, use Firefox, Opera (fechado), um arquivo cookies.txt ou “Buscar no navegador”. |
| `DL-119` | Banco de cookies do navegador não encontrado. | O navegador escolhido em Configurações → Download não foi encontrado ou nunca foi aberto. Escolha outro navegador, defina como “Nenhum” ou use um arquivo cookies.txt. |
| `FF-201` | FFmpeg não encontrado. | Reinstale o Iris Transcode (o FFmpeg vem embutido) ou instale o FFmpeg no PATH. |
| `FF-202` | Codificador indisponível neste FFmpeg. | Escolha outro codec ou use um FFmpeg compilado com esse codificador. |
| `FF-203` | O FFmpeg não conseguiu converter o arquivo. | Algum parâmetro não é aceito pelo codificador/contêiner escolhido; tente outra predefinição. |
| `FF-204` | Falha ao converter o áudio. | A combinação de formato, taxa de bits e taxa de amostragem não é aceita pelo codificador; tente outra qualidade. |
| `GEN-900` | Erro inesperado. | Tente de novo. Se continuar, ative o log de erros em Configurações e reporte o problema. |
| `IO-401` | Disco cheio. | Libere espaço na unidade da pasta de saída ou escolha outra pasta. |
| `IO-402` | Sem permissão para gravar o arquivo. | A pasta de saída é protegida, o arquivo está aberto em outro programa ou o antivírus bloqueou a gravação. |
| `IO-403` | Nome ou caminho do arquivo longo demais. | Escolha uma pasta de saída com caminho mais curto. |
| `NET-501` | Falha na conexão segura (SSL). | Data/hora do computador errada, antivírus/proxy interceptando HTTPS ou certificado inválido do site. |
| `NET-502` | Falha de conexão. | Sem internet, conexão instável, site fora do ar ou proxy mal configurado em Configurações. |

## English

| Código | Mensagem | Possível causa / o que fazer |
|---|---|---|
| `CV-301` | Invalid settings. | Review the highlighted conversion options. |
| `CV-302` | Could not read the source file. | The file is corrupt, incomplete (interrupted download) or not a media file. |
| `DL-100` | Download failed. | See the technical detail; try analyzing the link again or use “Find in browser”. |
| `DL-101` | This content requires login. | In Settings → Download, choose under “Browser cookies” the browser where you are logged in to the site and try again. |
| `DL-102` | Private video. | It can only be downloaded with cookies from an account that has access to the video. |
| `DL-103` | DRM-protected content. | The video is encrypted by the site (Netflix, Prime, Disney+ etc.) and cannot be downloaded. |
| `DL-104` | No video found at this link. | The post may only have an image or text. If the video plays in the browser, use “Find in browser”. |
| `DL-105` | Site not supported directly. | Use “Find in browser” to capture the video from the page's player. |
| `DL-106` | Video blocked in your region. | The site only allows the video in other countries. A proxy in Settings → Download may help. |
| `DL-107` | Link not found (404). | The address is wrong or the content was removed. |
| `DL-108` | Access denied by the site (403). | The site blocks downloads without login or outside the browser. Try browser cookies or “Find in browser”. |
| `DL-110` | The site is rate-limiting requests (429). | Too many downloads in a row from the same address. Wait a few minutes or lower the simultaneous tasks. |
| `DL-111` | Age-restricted content. | The site requires an adult account. In Settings → Download, choose the cookies of the browser where you are logged in. |
| `DL-112` | The chosen format is not available. | Choose “Automatic” under Specific format, or another quality, and try again. |
| `DL-113` | Video unavailable or removed. | The video was deleted, made private, or the live recording is not available yet. |
| `DL-114` | The stream has not started yet. | Try again when the live stream or premiere is on air. |
| `DL-116` | Invalid address. | Check that the whole link was copied, starting with https://. |
| `DL-117` | The browser is open and locked the cookie database. | Completely close the browser selected in Settings → Download (including in the system tray) and try again, or use Firefox, a cookies.txt file or “Find in browser”. |
| `DL-118` | The browser blocked cookie reading (Windows encryption). | Recent versions of Chrome and Edge block direct cookie reading on Windows. In Settings → Download, use Firefox, Opera (closed), a cookies.txt file or “Find in browser”. |
| `DL-119` | Browser cookie database not found. | The browser selected in Settings → Download was not found or has never been opened. Choose another browser, set it to “None” or use a cookies.txt file. |
| `FF-201` | FFmpeg not found. | Reinstall Iris Transcode (FFmpeg is bundled) or install FFmpeg on the PATH. |
| `FF-202` | Encoder not available in this FFmpeg. | Choose another codec or use an FFmpeg built with that encoder. |
| `FF-203` | FFmpeg could not convert the file. | Some parameter is not accepted by the chosen encoder/container; try another preset. |
| `FF-204` | Audio conversion failed. | The encoder does not accept this format, bitrate and sample rate combination; try another quality. |
| `GEN-900` | Unexpected error. | Try again. If it keeps happening, enable the error log in Settings and report the problem. |
| `IO-401` | Disk full. | Free up space on the output folder's drive or choose another folder. |
| `IO-402` | No permission to write the file. | The output folder is protected, the file is open in another program, or the antivirus blocked the write. |
| `IO-403` | File name or path too long. | Choose an output folder with a shorter path. |
| `NET-501` | Secure connection (SSL) failed. | Wrong computer date/time, an antivirus/proxy intercepting HTTPS, or an invalid site certificate. |
| `NET-502` | Connection failure. | No internet, unstable connection, site down or a misconfigured proxy in Settings. |

## Español

| Código | Mensagem | Possível causa / o que fazer |
|---|---|---|
| `CV-301` | Configuración no válida. | Revise las opciones de conversión resaltadas. |
| `CV-302` | No se pudo leer el archivo de origen. | El archivo está dañado, incompleto (descarga interrumpida) o no es un archivo multimedia. |
| `DL-100` | Falló la descarga. | Vea el detalle técnico; intente analizar el enlace de nuevo o use “Buscar en el navegador”. |
| `DL-101` | Este contenido requiere iniciar sesión. | En Configuración → Descarga, elija en “Cookies del navegador” el navegador en el que ha iniciado sesión en el sitio e inténtelo de nuevo. |
| `DL-102` | Vídeo privado. | Solo se puede descargar con cookies de una cuenta que tenga acceso al vídeo. |
| `DL-103` | Contenido protegido por DRM. | El sitio cifra el vídeo (Netflix, Prime, Disney+, etc.) y no se puede descargar. |
| `DL-104` | No se encontró ningún vídeo en este enlace. | La publicación puede tener solo imagen o texto. Si el vídeo aparece en el navegador, use “Buscar en el navegador”. |
| `DL-105` | Sitio no compatible directamente. | Use “Buscar en el navegador” para capturar el vídeo del reproductor de la página. |
| `DL-106` | Vídeo bloqueado en su región. | El sitio solo permite el vídeo en otros países. Un proxy en Configuración → Descarga puede ayudar. |
| `DL-107` | Enlace no encontrado (404). | La dirección es incorrecta o el contenido fue eliminado. |
| `DL-108` | Acceso denegado por el sitio (403). | El sitio bloquea descargas sin sesión o fuera del navegador. Pruebe con cookies del navegador o “Buscar en el navegador”. |
| `DL-110` | El sitio limitó las solicitudes (429). | Demasiadas descargas seguidas desde la misma dirección. Espere unos minutos o reduzca las tareas simultáneas. |
| `DL-111` | Contenido con restricción de edad. | El sitio exige una cuenta mayor de edad. En Configuración → Descarga, elija las cookies del navegador en el que ha iniciado sesión. |
| `DL-112` | El formato elegido no está disponible. | Elija “Automático” en Formato específico u otra calidad e inténtelo de nuevo. |
| `DL-113` | Vídeo no disponible o eliminado. | El vídeo fue eliminado, pasó a privado o la grabación del directo aún no está disponible. |
| `DL-114` | La transmisión aún no ha comenzado. | Inténtelo de nuevo cuando el directo o estreno esté en emisión. |
| `DL-116` | Dirección no válida. | Compruebe que el enlace se copió completo, empezando por https://. |
| `DL-117` | El navegador está abierto y bloqueó la lectura de las cookies. | Cierre por completo el navegador elegido en Configuración → Descarga (incluido en la bandeja del sistema) e inténtelo de nuevo, o use Firefox, un archivo cookies.txt o “Buscar en el navegador”. |
| `DL-118` | El navegador bloqueó la lectura de las cookies (cifrado de Windows). | Las versiones recientes de Chrome y Edge impiden la lectura directa de cookies en Windows. En Configuración → Descarga, use Firefox, Opera (cerrado), un archivo cookies.txt o “Buscar en el navegador”. |
| `DL-119` | No se encontró la base de datos de cookies del navegador. | No se encontró el navegador elegido en Configuración → Descarga o nunca se ha abierto. Elija otro navegador, seleccione “Ninguno” o use un archivo cookies.txt. |
| `FF-201` | FFmpeg no encontrado. | Reinstale Iris Transcode (FFmpeg viene incluido) o instale FFmpeg en el PATH. |
| `FF-202` | Codificador no disponible en este FFmpeg. | Elija otro códec o use un FFmpeg compilado con ese codificador. |
| `FF-203` | FFmpeg no pudo convertir el archivo. | Algún parámetro no es aceptado por el codificador/contenedor elegido; pruebe otro ajuste. |
| `FF-204` | Error al convertir el audio. | El codificador no acepta esta combinación de formato, tasa de bits y frecuencia de muestreo; pruebe otra calidad. |
| `GEN-900` | Error inesperado. | Inténtelo de nuevo. Si continúa, active el registro de errores en Configuración e informe del problema. |
| `IO-401` | Disco lleno. | Libere espacio en la unidad de la carpeta de salida o elija otra carpeta. |
| `IO-402` | Sin permiso para escribir el archivo. | La carpeta de salida está protegida, el archivo está abierto en otro programa o el antivirus bloqueó la escritura. |
| `IO-403` | Nombre o ruta del archivo demasiado largos. | Elija una carpeta de salida con una ruta más corta. |
| `NET-501` | Falló la conexión segura (SSL). | Fecha/hora del equipo incorrecta, antivirus/proxy interceptando HTTPS o certificado del sitio no válido. |
| `NET-502` | Fallo de conexión. | Sin internet, conexión inestable, sitio caído o proxy mal configurado en Configuración. |
