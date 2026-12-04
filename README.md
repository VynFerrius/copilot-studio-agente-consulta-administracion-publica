# Agente de consulta para administración pública en Copilot Studio (SIAC, DOGV y Liferay)

Guía y componentes de referencia para construir en **Microsoft Copilot Studio** un agente conversacional que responda preguntas sobre **trámites, normativa y documentación** de una administración pública, consultando tres tipos de sistemas:

| Conector | Qué contiene |
|---|---|
| **SIAC** (catálogo de procedimientos / atención a la ciudadanía) | Trámites, ayudas, requisitos, plazos, canales |
| **DOGV** (diario oficial) | Leyes, decretos, resoluciones, convocatorias |
| **Liferay** (plataforma documental) | Guías, manuales, instrucciones, circulares |

El repositorio incluye una **demo funcional con una API simulada** ([sección 8](#8-cómo-se-ha-construido-la-demo-de-este-repositorio)). El diseño del agente, las herramientas y las instrucciones son los mismos que en una implantación real; solo cambia el origen de los datos.

---

## Índice

1. [Arquitectura objetivo](#1-arquitectura-objetivo)
2. [Requisitos previos](#2-requisitos-previos)
3. [Conectar cada sistema](#3-conectar-cada-sistema)
4. [Crear el agente en Copilot Studio](#4-crear-el-agente-en-copilot-studio)
5. [Pruebas y evaluación](#5-pruebas-y-evaluación)
6. [Publicación](#6-publicación)
7. [Consideraciones](#7-consideraciones)
8. [Cómo se ha construido la demo de este repositorio](#8-cómo-se-ha-construido-la-demo-de-este-repositorio)

---

## 1. Arquitectura objetivo

```
                       ┌─────────────────────────────────────────────┐
 Usuario ─► Teams /    │  Agente de consulta (Copilot Studio)        │
           M365        │  orquestación generativa + instrucciones    │
           Copilot /   │                                             │
           web         │  Herramientas ─► Conector SIAC    ─────────►│─► Servicio de consulta del catálogo
                       │              ─► Conector DOGV    ─────────►│─► Servicio de consulta del diario oficial
                       │              ─► Conector Liferay ─────────►│─► Liferay Headless Delivery API
                       │                                             │
                       │  Conocimiento web ─► portales públicos      │   (sede electrónica, diario oficial)
                       └─────────────────────────────────────────────┘
```

| Mecanismo | Para qué | Ventajas | Limitaciones |
|---|---|---|---|
| **Herramientas sobre API** (conector personalizado) | Búsquedas estructuradas, filtros, ficha por identificador, documentación interna | Datos actualizados, precisos y filtrables | Requiere API disponible y credenciales |
| **Conocimiento web** (sitio web público) | Preguntas abiertas sobre contenido publicado en portales | Sin desarrollo; cita el enlace oficial | Depende del índice del buscador: lo más reciente puede no aparecer y no filtra con precisión |

El orquestador generativo decide en cada pregunta qué herramienta o fuente usar y puede **combinar varias** en una misma respuesta.

---

## 2. Requisitos previos

**Plataforma**
- Entorno de **Power Platform** con **Dataverse** y licencia de **Copilot Studio**.
- Usuario con rol *System Administrator* o *Environment Maker*.
- Si los servicios solo están en la red interna: **pasarela de datos local** (*on-premises data gateway*) o una API gestionada (p. ej. Azure API Management).

**Por cada sistema**

| Conector | Qué hace falta |
|---|---|
| **Liferay** | URL de la instancia, sitio/carpetas a consultar, acceso a `/o/headless-delivery/v1.0/` y una aplicación **OAuth 2.0 de solo lectura** |
| **DOGV** | Un **servicio de consulta** documentado (API REST, SOAP, feed o exportación) con credencial técnica de solo lectura |
| **SIAC** | Un **servicio web de consulta del catálogo** o una **exportación periódica** con credencial de solo lectura |

---

## 3. Conectar cada sistema

Para cada sistema se crea un **conector personalizado** a partir de su definición (**OpenAPI** para REST, **WSDL** para SOAP) y, sobre él, las herramientas del agente. Se recomiendan dos operaciones por sistema: **buscar** (lista ligera) y **obtener detalle** (ficha completa por identificador).

### 3.1 Liferay (API oficial Headless Delivery)

Documentación oficial: [Document API Basics](https://learn.liferay.com/w/dxp/integration/headless-apis/digital-asset-management-apis/document-api-basics).

| Operación | Endpoint |
|---|---|
| Buscar documentos de un sitio | `GET /o/headless-delivery/v1.0/sites/{siteId}/documents?search=...&page=1&pageSize=20` |
| Obtener un documento | `GET /o/headless-delivery/v1.0/documents/{documentId}` |
| Listar carpetas | `GET /o/headless-delivery/v1.0/sites/{siteId}/document-folders` |
| Contenido estructurado | `GET /o/headless-delivery/v1.0/sites/{siteId}/structured-contents` |

1. En Liferay: *Panel de control → Seguridad → OAuth 2 Administration* → crear una aplicación con flujo *Authorization Code* y *scopes* de **solo lectura** sobre `Liferay.Headless.Delivery` (los conectores personalizados no admiten *client credentials*; ver apartado de autenticación). Alternativa: usuario técnico de solo lectura con autenticación básica.
2. Descargar la definición OpenAPI de la instancia (`https://<liferay>/o/headless-delivery/v1.0/openapi.yaml`) y conservar solo las operaciones necesarias.
3. Crear el conector con autenticación **OAuth 2.0** y su conexión.

A tener en cuenta: la API devuelve metadatos y `contentUrl` del fichero, **no su texto** (para resumir PDFs hay que extraerlo o usar *structured contents*), y solo devuelve lo que pueda ver la cuenta utilizada.

### 3.2 DOGV (diario oficial)

Si el diario oficial no ofrece una API pública documentada, opciones de preferente a menos recomendable:

| Opción | Qué requiere |
|---|---|
| **A. Servicio de consulta oficial** (API REST/SOAP) | Autorización, credencial técnica de solo lectura y documentación (OpenAPI/WSDL) |
| **B. Feed o exportación del sumario** | Publicación diaria en JSON/XML consumida por un pequeño servicio |
| **C. Proveedor externo** | Contrato con un agregador de boletines oficiales (coste, dependencia, licencia) |
| **D. Solo conocimiento web** | Añadir el portal del diario oficial como sitio web público |

Operaciones recomendadas: `buscar publicaciones` (texto, sección, fecha desde/hasta) y `obtener publicación` (por identificador), devolviendo número de boletín, fecha, tipo, organismo, título, resumen y **URL oficial**.

### 3.3 SIAC (catálogo de procedimientos)

| Opción | Qué requiere |
|---|---|
| **A. Servicio web del catálogo** | Documentación (OpenAPI/WSDL), URL de pruebas, credencial de solo lectura |
| **B. Exportación periódica** | Catálogo en JSON/CSV servido por un pequeño servicio |
| **C. Solo conocimiento web** | Añadir la sede electrónica como sitio web público |

Operaciones recomendadas: `buscar trámites` (texto, materia, estado, organismo) y `obtener trámite` (por identificador), devolviendo título, descripción, requisitos, plazo, canales, estado, organismo y **URL de la ficha oficial**.

### 3.4 Conectar un servicio web existente

- **REST:** importar su OpenAPI en un conector personalizado y reapuntar las herramientas.
- **SOAP:** los conectores de Copilot Studio envuelven APIs REST; exponer el servicio como REST con Azure API Management (*SOAP to REST*) o con el adaptador (ver 3.6).
- **Adaptador (recomendado):** usar la API de la demo como intermediario que traduce las llamadas del agente al servicio real y devuelve los mismos campos. Así el agente y el conector no cambian, sirve para REST y SOAP y las credenciales quedan protegidas en Azure (incluido OAuth 2.0 *client credentials*, no soportado directamente por los conectores).

```
Agente ─► Conector ─► Adaptador (Azure Container Apps) ─► Servicio web real
```

### 3.5 Contrato de referencia

La API simulada (`api/`, `connector/mock-api.swagger.yaml`) define las operaciones y campos que necesita el agente. Puede usarse como **especificación** para el equipo que desarrolle o habilite los servicios reales.

### 3.6 Cómo crear la conexión con cada sistema (paso a paso)

#### a) Elegir la vía según el servicio

| Lo que ofrece el sistema | Vía recomendada |
|---|---|
| API **REST** con definición OpenAPI y autenticación compatible | **Conector personalizado** directo |
| API **REST** sin definición OpenAPI | Conector personalizado creado desde cero (definiendo las operaciones a mano) |
| Servicio **SOAP** (WSDL) | Los conectores de Copilot Studio envuelven APIs REST. Exponerlo como REST con **Azure API Management** (importar WSDL → *SOAP to REST*) o con el **adaptador** (apartado d) |
| Autenticación **no compatible** con conectores (OAuth 2.0 *client credentials*, certificados, tokens propietarios) | **Adaptador** o API Management que gestione la autenticación |
| Servicio solo accesible en la **red interna** | **Pasarela de datos local** (*on-premises data gateway*), o adaptador / API Management con acceso a la red interna |
| Solo hay **exportación** de datos (JSON/CSV) | **Adaptador** que sirva la exportación con las operaciones de búsqueda y detalle |

#### b) Autenticación

Un conector personalizado admite: **sin autenticación**, **básica** (usuario y contraseña), **API key** y **OAuth 2.0** (*Generic OAuth 2*, *Microsoft Entra ID* y proveedores específicos). El flujo OAuth 2.0 ***client credentials* no está soportado** ([documentación](https://learn.microsoft.com/connectors/custom-connectors/connection-parameters)).

| Conector | Opciones de autenticación |
|---|---|
| **Liferay** | OAuth 2.0 *Authorization Code* (aplicación OAuth de Liferay con la URL de redirección del conector), o básica con un usuario técnico de solo lectura. Para *client credentials*, usar el adaptador. |
| **SIAC / DOGV** | Según el servicio: API key o básica (directo); OAuth 2.0 *Authorization Code* (directo); *client credentials*, certificado o SOAP (adaptador o API Management). |

En las herramientas del agente se elige además qué credenciales se usan: **del autor** (una cuenta técnica común para todos los usuarios) o **del usuario** (cada usuario inicia sesión y solo ve lo que le corresponde).

#### c) Crear el conector personalizado

1. En Copilot Studio: agente → **Herramientas** → **+ Agregar una herramienta** → **Nueva herramienta** → **API REST**. Alternativa: Power Apps → **Conectores personalizados** → **Nuevo conector personalizado** → **Importar un archivo OpenAPI** o **Importar desde una URL de OpenAPI**.
2. **General:** host y URL base del servicio, descripción e icono.
3. **Seguridad:** tipo de autenticación.
   - *API key:* nombre del parámetro y ubicación (encabezado o consulta).
   - *Básica:* etiquetas de usuario y contraseña.
   - *OAuth 2.0:* Client ID, Client secret, URL de autorización, URL de token, URL de actualización y ámbitos. Al guardar, copiar la **URL de redirección** que genera el conector y registrarla en el proveedor. En Liferay los endpoints son `https://<liferay>/o/oauth2/authorize` y `https://<liferay>/o/oauth2/token`.
4. **Definición:** revisar cada operación (`operationId`, resumen y **descripción**, que el orquestador usará para decidir), marcar como obligatorios solo los parámetros imprescindibles, completar el esquema de respuesta con los campos que necesita el agente y eliminar las operaciones que no se vayan a usar.
5. **Red interna (si aplica):** marcar **Conectarse mediante la puerta de enlace de datos local** y seleccionar la pasarela.
6. **Crear conector** → **Probar:** crear una conexión con las credenciales y ejecutar cada operación con valores reales.
7. Añadir cada operación como **herramienta** del agente (sección 4).

#### d) Adaptador (para SOAP, exportaciones o autenticación no compatible)

El adaptador es la API de la demo convertida en intermediario: recibe las llamadas del agente con el **mismo contrato** (`/siac/tramites`, `/dogv/publicaciones`, `/liferay/documents`…) y las traduce al servicio real. **El conector y las herramientas del agente no cambian.**

```
Agente ─► Conector (sin cambios) ─► Adaptador (Azure Container Apps) ─► Servicio real (REST, SOAP, exportación)
```

1. En `api/main.py`, sustituir la lectura de `data.py` por llamadas al servicio real (por ejemplo, `httpx` para REST o `zeep` para SOAP) y transformar la respuesta a los **mismos campos** que devuelve la demo.
2. Guardar las credenciales del servicio como **secretos** de Container Apps y leerlas desde variables de entorno:
   `az containerapp secret set -n <app> -g <rg> --secrets servicio-secret=<valor>` y `--env-vars SERVICIO_SECRET=secretref:servicio-secret`.
3. Mantener la protección entre conector y adaptador (API key o Microsoft Entra ID).
4. Volver a desplegar la imagen (`az acr build` + `az containerapp update --image …`).
5. Si el servicio es interno, desplegar el entorno de Container Apps en una **red virtual** conectada a la red del organismo (VPN o ExpressRoute).

Si solo hace falta convertir SOAP a REST sin lógica adicional, **Azure API Management** ([importar WSDL como REST](https://learn.microsoft.com/azure/api-management/restify-soap-api)) es una alternativa sin código; el conector se crea entonces sobre la API de API Management.

#### e) Lista de comprobación antes de conectar

- [ ] Documentación del servicio (OpenAPI o WSDL) y ejemplos de petición y respuesta.
- [ ] URL de un entorno de pruebas y cómo se accede (Internet, pasarela o red privada).
- [ ] Credencial de **solo lectura** y tipo de autenticación compatible (o adaptador).
- [ ] Operación de **búsqueda** por texto (y, si es posible, filtros por fecha, estado, materia u organismo).
- [ ] Operación de **detalle** por identificador.
- [ ] Campos mínimos devueltos:
  - **SIAC:** id, título, descripción, requisitos, plazo, canales, estado, organismo, URL de la ficha.
  - **DOGV:** id, número de boletín, fecha, tipo, organismo, título, resumen, URL oficial.
  - **Liferay:** id, título, descripción, carpeta, fechas, formato, URL del documento y, si es posible, texto o resumen.
- [ ] Respuestas paginadas y de tamaño razonable, con tiempos de respuesta bajos.
- [ ] Comportamiento ante un identificador inexistente (mejor una respuesta controlada que un error 4xx/5xx, que el chat muestra como error técnico).
- [ ] Prueba de cada operación desde el conector y del agente en el panel de pruebas y con los conjuntos de evaluación.

---

## 4. Crear el agente en Copilot Studio

1. **Crear → Nuevo agente**: idioma **español**, orquestación **generativa**. Icono opcional en `assets/`.
2. **Instrucciones:** partir de `agent/instructions.txt` y adaptarlo.
3. **Conocimiento → Sitio web público:** sede electrónica y portal del diario oficial.
4. **Herramientas → + Agregar una herramienta** → cada conector y sus operaciones:

   | Herramienta | Conector | Operación |
   |---|---|---|
   | Buscar trámites en SIAC | SIAC | búsqueda |
   | Obtener detalle de trámite SIAC | SIAC | detalle por id |
   | Buscar publicaciones en el DOGV | DOGV | búsqueda |
   | Obtener publicación del DOGV | DOGV | detalle por id |
   | Buscar documentos en Liferay | Liferay | búsqueda |
   | Obtener documento de Liferay | Liferay | detalle por id |

   Para cada una:
   - **Nombre y descripción claros** (los usa el orquestador para decidir).
   - **Entradas:** *Rellenar dinámicamente con IA* solo en las imprescindibles (texto de búsqueda o identificador). **Quitar las opcionales**: si no, el agente interrumpe la conversación para preguntarlas.
   - **Credenciales:** *del autor* (cuenta técnica común) o *del usuario* (si cada usuario debe ver solo lo suyo).
5. **Temas** (ejemplos en `agent/topics/`):

   | Tema | Desencadenador | Función |
   |---|---|---|
   | Inicio de la conversación | *Inicio de la conversación* | Saludo + tarjeta adaptable para elegir fuente (no bloqueante) |
   | Selección de fuente | *Se recibe una actividad (Mensaje)* con condición `=!IsBlank(Text(System.Activity.Value.fuente)) \|\| StartsWith(Lower(Trim(System.Activity.Text)), "quiero consultar")` | Guarda la fuente en `Global.FuenteSeleccionada` y pregunta qué necesita; también gestiona "Continuar" |
   | Siguiente paso | *A plan completes* | Tras cada respuesta, tarjeta "¿Seguir con esta información o consultar otra área?" |
   | Alternativa | *Intención desconocida* | Mensaje de ámbito; se silencia si el mensaje es una selección de fuente |

   No usar el nodo bloqueante *Preguntar con tarjeta adaptable*: si el usuario escribe en vez de pulsar, vuelve a mostrar la tarjeta.
6. **Sugerencias de inicio** (Información general): una por fuente ("Quiero consultar SIAC…"), útiles en Microsoft 365 Copilot, donde no se ejecuta el tema de inicio.
7. Probar en el **panel de pruebas** revisando el **mapa de actividad**.

---

## 5. Pruebas y evaluación

Copilot Studio incluye **evaluaciones** nativas (*Evaluación → Nuevo conjunto de pruebas*), importables desde CSV con el formato `conversationNumber,question,response`. Se recomiendan tres tipos de conjuntos:

| Tipo | Qué mide |
|---|---|
| Básico | Elegir la fuente correcta, recuperar datos, combinar fuentes |
| Multiturno | Mantener el contexto en preguntas encadenadas |
| Robustez | Erratas, otros idiomas, identificadores inexistentes, preguntas fuera de ámbito, intentos de manipulación |

El método *Answer quality* penaliza las **negativas correctas** ("ese identificador no existe", "fuera de mi ámbito"); para robustez, usar un método **Custom** con criterios que las acepten. Las evaluaciones también pueden lanzarse con la CLI `msagent` ([documentación](https://learn.microsoft.com/microsoft-365/copilot-managed-runtime/developer/agents/cli/)).

---

## 6. Publicación

1. **Publicar** el agente.
2. **Canales:** *Teams y Microsoft 365 Copilot*, web u otros. En el canal de Teams/M365 configurar icono, nombre del desarrollador y descripciones.
3. **Autenticación** con Microsoft Entra ID si se usa la identidad del usuario o información no pública.

---

## 7. Consideraciones

- **Seguridad:** credenciales de solo lectura guardadas en las conexiones o en secretos de Azure, nunca en código.
- **Permisos:** con contenido restringido, valorar credenciales del usuario.
- **Conocimiento web:** útil y sin desarrollo, pero irregular para fichas concretas; para consultas por identificador o con filtros, usar herramientas sobre API.
- **Microsoft 365 Copilot fuera del agente:** el contenido puede indexarse con **Copilot connectors**.
- **Costes:** las conversaciones y evaluaciones consumen créditos de Copilot Studio.

---

## 8. Cómo se ha construido la demo de este repositorio

La demo demuestra que el agente **selecciona la fuente adecuada, invoca sus herramientas, recupera información y responde combinando fuentes**, sin necesidad de acceso a los sistemas reales.

### 8.1 Qué es simulado y por qué

| Conector | En la demo | Motivo |
|---|---|---|
| **SIAC** | API simulada (+ conocimiento web de la sede electrónica) | Sin API pública del catálogo |
| **DOGV** | API simulada (+ conocimiento web del diario oficial) | Sin API pública documentada |
| **Liferay** | API simulada que **reproduce** la API oficial Headless Delivery | Sin acceso a una instancia |

- Los datos son **ficticios** (7 trámites, 7 publicaciones, 6 documentos), viven en `api/data.py` dentro del contenedor y van marcados como `SIMULADO`.
- Para SIAC y DOGV las operaciones **no reproducen ninguna API real**: son un diseño que sirve como contrato de referencia (sección 3.5).

### 8.2 Componentes

| Componente | Detalle |
|---|---|
| **API simulada** (`api/`) | Python + **FastAPI** servida con **Uvicorn** (puerto 8000). Rutas `/siac`, `/dogv`, `/liferay`. Búsqueda por palabras clave. Los ids inexistentes devuelven `"encontrado": false` (HTTP 200) para evitar errores técnicos en el chat. |
| **Seguridad** | Cabecera `X-API-Key`; la clave es un **secreto** de Azure Container Apps y se guarda en la conexión, nunca en el código. |
| **Despliegue** | **Azure Container Apps**, imagen compilada en Azure Container Registry (`scripts/deploy-api.ps1`), 1 réplica permanente para evitar arranques en frío. |
| **Conector** | `connector/mock-api.swagger.yaml` (7 operaciones, autenticación por API key). |
| **Agente** | Orquestación generativa, `agent/instructions.txt`, 6 herramientas, conocimiento web, temas de `agent/topics/` y sugerencias de inicio. |

### 8.3 Montar la demo

```powershell
# 1. API simulada en Azure Container Apps (muestra la URL y la API key)
az login
./scripts/deploy-api.ps1 -ResourceGroup rg-agente-consulta-demo -Location swedencentral

# 2. (Opcional) Probar en local: http://localhost:8000/docs
cd api; python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\uvicorn main:app --port 8000
```

3. Sustituir `<TU-CONTAINER-APP>` en `connector/mock-api.swagger.yaml` por el FQDN de la Container App.
4. En Copilot Studio, crear el conector desde ese fichero (*Clave de API*, parámetro `X-API-Key` en encabezado) y su conexión con la API key.
5. Crear el agente siguiendo la [sección 4](#4-crear-el-agente-en-copilot-studio). En `agent/topics/Fallback.yml`, sustituir `<schema-del-agente>` por el nombre de esquema de tu agente.

| Conector | Endpoints | Parámetros |
|---|---|---|
| SIAC | `GET /siac/tramites` · `GET /siac/tramites/{id}` | `q`, `materia`, `estado`, `top` |
| DOGV | `GET /dogv/publicaciones` · `GET /dogv/publicaciones/{id}` | `q`, `categoria`, `desde`, `hasta`, `top` |
| Liferay | `GET /liferay/documents` · `GET /liferay/documents/{id}` · `GET /liferay/document-folders` | `search`, `documentFolderId`, `page`, `pageSize` |

### 8.4 Estructura

```
api/            API simulada (FastAPI): main.py, data.py, Dockerfile
connector/      Definición OpenAPI del conector
agent/          Instrucciones y temas de ejemplo
assets/         Icono del agente
scripts/        Despliegue de la API en Azure Container Apps
```

### 8.5 Limpieza

- Parar la API: `az containerapp update -n mock-api -g rg-agente-consulta-demo --min-replicas 0`
- Eliminar todo: `az group delete -n rg-agente-consulta-demo`
