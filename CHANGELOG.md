# Changelog

Aquí se documentan todos los cambios relevantes del proyecto.
El formato sigue [Keep a Changelog](https://keepachangelog.com/es/1.1.0/), y el proyecto usa
[versionado semántico](https://semver.org/lang/es/).

Desde la `1.0.0`, un cambio incompatible solo llega con una versión mayor.

## [Sin publicar]

## [1.3.0]

### Añadido

- **Paginación en `clientes` y `webhooks`**: `listar` acepta `limite` y `cursor`, y el nuevo
  `iterar` recorre todas las páginas. La API devuelve 20 elementos por página si no se pide
  otra cosa (máximo 100), así que `listar()` a secas solo traía los 20 primeros, aunque la
  documentación decía que los traía todos. `listar` sigue devolviendo un diccionario.
- **`SubmissionInProgressConflictError`** para el `409 SUBMISSION_IN_PROGRESS` de
  `ticketbai.subsanar`. Es un `ConflictError`, como cualquier otro `409`, y también un
  `SubmissionInProgressError`, la excepción que se lanzaba hasta ahora: el código que ya la
  capturaba sigue funcionando.

### Corregido

- **`500 XML_PERSIST_ERROR` al anular en TicketBAI**: el cliente lo trataba como no
  reintentable. En `anular` no queda nada registrado ni encadenado, así que ahora
  `XmlPersistError.reintentable` vale `True` y se reintenta solo. En `crear` sigue sin
  reintentarse: la factura ya está firmada y encadenada.

### Documentación

- **`representacion.firmar` no registra la firma**: devuelve el PDF firmado, que hay que enviar
  a `verificar`. `generar` devuelve el PDF en `pdfBase64`, no una URL.
- **Webhooks**: una entrega tiene 3 intentos y después se pierde; `factura.registrada` llega una
  vez por factura; una anulación rechazada llega como `factura.rechazada`; y
  `vincular_clientes` responde `200` aunque algún NIF no se vincule (lee `errores`).
- **`ticketbai.subsanar`** solo corrige facturas rechazadas, y **`ticketbai.anular`** no se
  encadena. En los dos sistemas, `anular` exige que la factura esté registrada.
- **`facturas.esperar_verdicto`** no sirve para la subsanación de una factura ya registrada:
  devuelve el veredicto anterior.
- **`clientes.modificar`** ignora `hacienda` sin dar error (se decía que respondía `409`), y se
  completan los códigos `409` de `crear`, `cambiar_estado` y `promover`.
- **Firma online**: disponible para todas las cuentas; `cancelar_firma` solo cierra la sesión
  con la clave de LIVE.
- **`dispositivos.solicitar_activacion`**: cada llamada envía un aviso nuevo.
- Se precisan el alcance del `402`, las fechas de `facturas.listar`, `idTbai`,
  `documentoDisponible`, y qué llamadas se reintentan tras un error de red.
- Los ejemplos usan `B00000000` como emisor y `B11111119` como destinatario.
- **`idRegistro` en `ticketbai.anular` y `verifactu.anular`**: los docstrings nombran el id del
  registro de anulación que devuelve la API, el que recibe `registros.obtener`; en TicketBAI, la
  API marca `idAnulacion` como obsoleto (mismo valor: lee `idRegistro`).

## [1.2.1]

### Documentación

- **`lineas` en `ticketbai.crear` y `ticketbai.subsanar`**: es obligatorio en Araba **y en
  Gipuzkoa**, cuyas haciendas rechazan las facturas sin líneas de detalle (la documentación
  decía que solo en Araba), y opcional en Bizkaia. Recomendamos enviarlas siempre.
- **`400 VALIDATION_ERROR` sin `lineas` en Gipuzkoa**: como ya ocurría en Araba, `crear` y
  `subsanar` responden `400 VALIDATION_ERROR` cuando la provincia es Gipuzkoa y `lineas`
  falta, es `null`, está vacío o no es una lista, sin firmar nada. Llega como
  `ValidationError`. El cliente no cambia ni valida esta regla: la aplica la API.

## [1.2.0]

### Añadido

- **Evento `factura.aceptada_con_errores`** en `webhooks.EVENTOS` (el cuarto, tras
  `factura.anulada`), y en `webhooks.Entrega` las propiedades `aceptada_con_errores` y
  `motivo_errores` (un `MotivoErrores` con el `codigo` y la `descripcion` de la AEAT, que
  pueden venir vacíos). Solo VeriFactu: la AEAT ha aceptado el registro con errores, así
  que está presentado, pero hay que corregirlo con una subsanación (`subsanar`). Se envía
  una vez por registro; `factura.registrada` llega cuando la AEAT acepta la subsanación.
  No es un rechazo: `entrega.rechazada` vale `False` y `motivo_rechazo`, `None`. Es
  opcional en `eventos`; un webhook que ya tiene una lista de `eventos` guardada no lo
  recibe hasta que lo añadas.

## [1.1.1]

### Documentación

- **`canal` en `representacion.firmar_identidad`**: el código de la firma llega siempre por
  SMS al móvil del firmante. `"sms"` es el único valor de `canal` y el que la API usa por
  defecto (la documentación decía `"email"`); con cualquier otro responde
  `400 VALIDATION_ERROR` sin abrir nada. El cliente no cambia: `canal` sigue siendo opcional
  y solo se envía si lo indicas.
- **`409 PAYMENT_PENDING` en `representacion.firmar_identidad`**: si la cuenta tiene un pago
  pendiente no se abre ninguna sesión nueva; una sesión ya abierta se sigue devolviendo con
  su enlace. Llega como `ConflictError`, con el código en `exc.code`.

## [1.1.0]

### Añadido

- **`representacion.firmar_identidad(nif, canal=, url_retorno=, acepta_cobro_si_falla=)`**
  (`POST /v1/clientes/{nif}/representacion/firmar-identidad`): inicia la «Firma online», la
  firma del documento de representación con DNI y selfie para autónomos sin certificado
  digital. Devuelve el enlace (`url`) que hay que enviar al firmante y el bloque `cobro` con
  el precio. Tiene coste por sesión, y por eso solo funciona con una clave de LIVE
  (`409 PRODUCTION_REQUIRED` con una de TEST). Mientras la sesión siga abierta, repetir la llamada
  devuelve la misma con `yaExistente`, y por eso el cliente la reintenta tras un error de
  red o un `502 IDENTITY_PROVIDER_UNAVAILABLE`.
- **Eventos `representacion.firmada`, `representacion.en_revision` y
  `representacion.rechazada`** en `webhooks.EVENTOS`, y en `webhooks.Entrega` las
  propiedades `nif`, `estado_representacion`, `representacion_firmada`,
  `representacion_en_revision` y `representacion_rechazada`. Estos eventos no llevan
  factura: `id_factura` y `nif_emisor` valen `None`, y `entrega.rechazada` sigue siendo
  `True` solo para `factura.rechazada`.

### Documentación

- **`sesionIdentidad` en `representacion.estado`**: la sesión de firma online del cliente
  (`estado`, `canal`, `caducaEn`, `iniciadaEn`, `url`, `motivo`, `nuevaSesionDesde`,
  `intentosFallidosGratisRestantes`); falta si el cliente nunca inició una.
- **`representacion.cancelar_firma`** también termina una sesión de firma online abierta: el
  enlace deja de funcionar, no se cobra nada y no se envía ningún evento.

## [1.0.0]

Primera versión estable. Respecto a la `0.5.2` no cambia ningún método, parámetro ni
excepción: lo que ya funciona sigue funcionando igual.

### Cambios

- **Elegir `live` ya no emite `LiveEnvironmentWarning`.** Era un recordatorio de la fase
  beta. La clase sigue exportada para que un
  `warnings.filterwarnings(..., category=veribai.LiveEnvironmentWarning)` existente siga
  importando, y se retirará en la `2.0.0`. `client.origen_entorno` sigue diciendo quién
  eligió el entorno.
- El clasificador de PyPI pasa de *Beta* a *Production/Stable*.

### Documentación

- **`epigrafeIAE` en `clientes.crear`/`modificar`** (`tbai-bizkaia`): obligatorio también
  para una `empresa` cuyo NIF empieza por `E` o `J` (entidad en atribución de rentas:
  comunidad de bienes, sociedad civil), que Bizkaia lleva al LROE 140. Las demás empresas
  no pueden llevarlo. Un alta de TicketBAI de ese emisor sin epígrafe responde `400` antes
  de firmar nada.
- **`direccion` del cliente propio** en `clientes.crear`/`modificar`: en el NIF de la propia
  cuenta es también la dirección fiscal de la cuenta (en LIVE siempre; en TEST solo
  mientras no haya emisor en LIVE). Si esa copia falla, la respuesta lleva `aviso`.
- **Reintentos ante caída de la hacienda foral** (TicketBAI) en `registros.listar`/`iterar`/
  `cambios_desde`/`obtener`: un «servicio no disponible» (`006` en Gipuzkoa y Araba, una
  respuesta ilegible o un fallo de transporte) ya no deja el registro `rechazada`; se
  reenvía el mismo fichero firmado con esperas crecientes durante unas 24 horas y el
  registro sigue `en_cola`. El historial va en `reintentosHacienda`, `primerReintentoEn`,
  `ultimoReintentoEn`, `proximoReintentoEn`, `codigoReintento` y `mensajeReintento`, solo
  cuando ha habido algún intento. `ticketbai.subsanar` responde `409
  RESEND_UNMODIFIED_REQUIRED` solo ante un rechazo por certificado (`001`/`007`), y
  `facturas.esperar_verdicto` puede agotar su `timeout` mientras dura la caída.
- El `README` indica que `/v1/documentos/*` y `/v1/eet/*` no tienen método en el cliente.

## [0.5.2]

### Documentación

- **`documentoDisponible` en `facturas.listar`/`iterar`/`obtener`**: vale `true` solo en las
  facturas emitidas desde el panel de VeriBai con el PDF guardado; en las demás la clave falta,
  nunca es `false`. Las facturas enviadas por la API no lo traen. El PDF solo se descarga desde
  el panel, así que el cliente no tiene método para ello.

## [0.5.1]

### Documentación

- **`idTbai` en la lectura de facturas y registros** (TicketBAI): `facturas.obtener`/`buscar`
  lo devuelven con el identificador vigente (una subsanación genera uno nuevo), y cada registro
  de alta o subsanación, en el detalle y en `registros.obtener`, lleva el suyo. Las anulaciones
  y VeriFactu no lo traen: la clave falta, nunca es `null`. `ticketbai.crear` lo incluye ahora
  también al repetir (`yaExistente: true`). No es `idRegistroTbai`, que es el justificante de
  la hacienda.
- **Respuesta de la hacienda en `registros.listar`/`iterar`/`cambios_desde`** (TicketBAI): cada
  registro trae `codigoRespuestaTbai`, `mensajeRespuestaTbai`, `idRegistroTbai` e `idTbai`, como
  en el detalle, cuando tienen valor. Las filas de VeriFactu no los traen.

## [0.5.0] - 2026-10-15

### Añadido

- **`clientes.promover(nif)`** (`POST /v1/clientes/{nif}/promover`): copia un cliente de TEST
  a LIVE, solo la identidad fiscal; el mandato firmado en TEST vale en LIVE. Sirve cualquiera
  de las dos claves de la cuenta. Ocupa un asiento de LIVE, salvo si el cliente ya estaba allí
  (`200` con el existente, se puede repetir). Los `409` llevan tres `code`:
  `LIVE_NOT_PROVISIONED`, `CLIENT_DELETED_IN_LIVE` y `CLIENT_LIMIT_REACHED`.

## [0.4.1] - 2026-10-02

### Cambios incompatibles

- **`INVOICE_HAS_RECTIFICATIVAS` es `409` también en `ticketbai.anular`** (antes `400`; API
  desde 2026-10-02): ahora lanza `ConflictError` en vez de `ValidationError`, como en
  VeriFactu. `details` tiene la misma forma en los dos: `idFactura`, `numSerieFactura`,
  `serie`, `numero`, `fechaExpedicion` y `rectificativas`. En VeriFactu, `details.fecha` pasa a
  llamarse `fechaExpedicion`, sin alias.

### Documentación

- **`yaExistente: true` en toda repetición de un `crear`** (VeriFactu y TicketBAI, API desde
  2026-10-02): reenviar la misma factura responde `200` con la ya guardada y `yaExistente:
  true`, esté aún en proceso o ya registrada (antes, solo la que estaba en proceso). Quiere
  decir «esto ya lo teníamos; no se ha creado nada». No aparece en una factura nueva.
- **Repetir `verifactu.anular` ya no da `409 ALREADY_CANCELLED`** (API desde 2026-10-02):
  responde `200` con la anulación existente (`data.creadoEn` y `data.estado` son los suyos) y
  `data.yaAnulada: true`, en cualquier estado salvo rechazada por la AEAT, que sí deja pasar
  otra. Igual que `ticketbai.anular`. Si capturabas `AlreadyCancelledError` en este caso, ahora
  mira `data.yaAnulada`. La excepción se mantiene por compatibilidad (`ALREADY_EXISTS` queda
  solo para una carrera teórica).
- **`facturas.estado()` y `esperar_verdicto()` con una factura sin alta** (la que VeriBai solo
  conoce por una anulación `sinRegistroPrevio`; API desde 2026-10-02): `/estado` ya no da
  `404`, lee el último registro. Anulación aceptada: `Verdicto.anulada`; sin respuesta aún,
  sigue esperando; rechazada, `Verdicto.rechazada`. `facturas.obtener()` coincide, también en
  `csvAeat`: los dos dan el CSV de la anulación aceptada (antes, `null` en el detalle). En una
  factura con alta, `csvAeat` sigue siendo el del envío que aceptó el alta o subsanación vigente;
  una anulación no lo sustituye.

## [0.4.0] - 2026-10-01

### Cambios incompatibles

- **`serieNumero` pasa a llamarse `numSerieFactura`** en las respuestas de crear, subsanar y
  anular (VeriFactu y TicketBAI), con `serie` y `numero` por separado al lado, como en las rutas
  de lectura (API desde 2026-10-01). En `verifactu.anular` van dentro de `data`; `ticketbai.anular`
  gana `numSerieFactura`. También en el cuerpo del 409 `INVOICE_IDENTITY_CONFLICT` y en
  `details` de `INVOICE_HAS_RECTIFICATIVAS`. Sin alias. Con esto, la línea de 0.3.0 «en todas
  las respuestas» pasa a ser cierta.

### Añadido

- `Verdicto.csv_aeat` deja de ser `None` en las facturas VeriFactu registradas desde el
  2026-10-01: `csvAeat` aparece ahora en `GET /v1/facturas/{id}/estado`, `GET /v1/facturas/{id}`
  y la lista. Las registradas antes siguen sin él (no hay relleno). Es el CSV del envío que aceptó
  el registro vigente; las facturas enviadas juntas comparten CSV.
- `verifactu.anular` acepta `facturaAnulada.nombreEmisor` (opcional, máx. 120). Obligatorio en la
  práctica cuando VeriBai no tiene el alta (normalmente `sinRegistroPrevio: true`): debe coincidir
  con el censo de la AEAT, si no, `400 VALIDATION_ERROR`.

## [0.3.1] - 2026-10-01

### Documentación

- `cumplimiento.declaracion_responsable()` documenta la forma de la respuesta (`url` y
  `lastModified`).

## [0.3.0] - 2026-09-27

### Cambios incompatibles

- **`numeroFactura` pasa a llamarse `numSerieFactura`** en todas las respuestas (facturas, registros,
  `estado`, webhooks). Mismo valor: serie y número concatenados, como el `NumSerieFactura` de la AEAT.
  Renombrado antes del lanzamiento (2026-09-24); el nombre antiguo desaparece, no hay alias.

### Añadido

- `serie` y `numero` por separado en `GET /v1/facturas/{id}`, `…/estado`, `GET /v1/registros[/{id}]`
  y en `datos` de los webhooks. Siempre presentes; `""` en facturas creadas antes del 2026-09-24.
  No aparecen en la lista `GET /v1/facturas`.
- `registros.listar`/`iterar` aceptan `veredicto_desde` y `estado` (API desde 2026-09-27) (`aceptada`,
  `aceptada_con_errores`, `rechazada`) para listar registros por **cuándo respondió la
  autoridad**, solo los ya respondidos. `veredicto_desde` exige zona horaria: un `datetime`
  sin `tzinfo` lanza `FechaError` antes de enviar nada. Con `estado`, una página puede venir
  corta o vacía y seguir teniendo `proximaPagina`; `iterar` sigue hasta `null`.
- `registros.cambios_desde(nif, desde)`: una pasada del feed de veredictos, más antiguo
  primero. Tras recorrerla, `proximo_desde` da el siguiente límite (último
  `envioCompletadoEn` menos 60 s de solape). Por ese solape, los registros del final de una
  pasada vuelven al principio de la siguiente: pasa el mismo `vistos={}` a cada pasada (o
  haz tu proceso idempotente) para deduplicar entre pasadas, no solo dentro de una. `vistos`
  guarda cada clave con su `envioCompletadoEn` y se poda tras cada pasada a las que aún pueden
  repetirse (~1 minuto de registros), así que no crece aunque el proceso sondee durante meses.
  Vive en memoria: entre reinicios, la idempotencia es cosa tuya. La clave es
  `(idFactura, idRegistro, estado)`, expuesta como `clave_cambio`: `idRegistro` solo es único
  dentro de una factura, y deduplicar solo por él pierde registros reales.

### Documentación

Contrato de la Invoicing API del 2026-09-24: solo campos opcionales nuevos, validación más
estricta y semántica documentada. Sin cambios de rutas, autenticación ni códigos de error, y
el cliente no valida nada de esto: la API responde `400` con el campo.

- **TicketBAI `lineas[]`**: `descripcion`, `importeUnitario` e `importeTotal` son obligatorios
  en todas las provincias; `cantidad` (por defecto `"1"`) y `descuento`, opcionales. Hasta 12
  enteros y 8 decimales, que `Decimal` conserva. `importeUnitario` es sin IVA, `descuento` va
  **en euros** para toda la línea (no en %) y nunca negativo, e `importeTotal` es con IVA tras
  el descuento.
- **TicketBAI `rectificativa`**: `importes` (`baseRectificada`, `cuotaRectificada`,
  `cuotaRecargoRectificada?`) obligatorio con `tipo: "S"` y prohibido con `tipo: "I"`; máximo
  100 facturas en `facturasRectificadas`, y `serie`/`numero` de hasta 20 caracteres (también
  en `facturasSustituidas`).
- **TicketBAI**, campos ya aceptados que el esquema ahora lista: `descripcion` (≤250),
  `fechaOperacion` (`DD-MM-YYYY`, acepta `date`), y `destinatario.direccion` (≤250) /
  `codigoPostal` (≤20). `retencionSoportada` no puede ser negativa.
- **VeriFactu `especial`**, ahora un objeto tipado y transmitido entero a la AEAT:
  `facturaSimplificadaArt7273`, `facturaSinIdentifDestinatarioArt61d`, `emitidaPor`,
  `tercero`, y los nuevos `cupon` (`"S"`/`"N"`), `numRegistroAcuerdoFacturacion` (≤15) e
  `idAcuerdoSistemaInformatico` (≤16). `aux.refExterna` se acepta pero **no llega a la AEAT**.
- **VeriFactu `totales`**: `cuotaTotal` e `importeTotal` llegan a la AEAT tal cual los
  declaras, con el recargo de equivalencia incluido en ambos.
- Enlaces a la web (https://veribai.com) y a la documentación (https://veribai.com/docs) al
  principio del README.

## [0.2.2] - 2026-09-23

### Documentación

- Ejemplo en el README de un destinatario extranjero con `idOtro` (`{codigoPais?, idType, id}`,
  en lugar de `nif`). El cliente no valida `idOtro` ni las claves por impuesto: la API responde
  `400`.
- Ejemplo en el README de una factura TicketBAI intracomunitaria (`clavesRegimen`, líneas con
  `operacionExenta`, `causaNoSujecion` y `tipoOperacion`). Los campos nuevos de TicketBAI
  viajan sin cambios en el cliente.
- El NIF de destinatario de los ejemplos (`B98765432`) tenía el dígito de control mal y la API
  ahora lo rechaza con `400`. Sustituido por `B00000000`, un marcador: pon ahí el NIF de tu
  cliente. El ejemplo de `client.nif.validar` usa el mismo.

## [0.2.1] - 2026-09-23

### Cambiado

- **`client.facturas.qr()` usa la nueva respuesta JSON de la API.** `GET /v1/facturas/{id}/qr`
  ya no devuelve un cuerpo binario `image/png`, sino `{"qrBase64": ..., "urlValidacion": ...}`,
  con los mismos campos que la respuesta de alta. El método sigue devolviendo los bytes del
  PNG y ahora lanza `VeriBaiError` si `qrBase64` falta o no es un PNG. Ya no se envía
  `Accept: image/png`.
- `qrBase64` es base64 sin prefijo `data:`, tanto aquí como en las respuestas de alta.

## [0.2.0] - 2026-09-22

Primera batería de pruebas contra el entorno TEST real, ejecutada el 2026-09-22 instalando el
paquete publicado en PyPI. Todo lo funcional pasó: alta, verdicto, QR, XML, anulación,
paginación, idempotencia y firma de webhooks, en VeriFactu y en TicketBAI. Los cambios de
abajo son lo que esa sesión dejó al descubierto.

### Añadido

- **`RateLimitError.cuota_agotada`**, que separa las dos situaciones distintas que comparten
  el `429`. Un *throttle* es una ráfaga por encima del límite por segundo y se despeja al
  segundo siguiente; un cupo mensual agotado seguirá agotado cuatro intentos después. Las dos
  llegan **sin campo `code`**, así que `code` vale `None` en ambas y no las
  distingue: este es el único sitio de la biblioteca donde la regla de «ramifica siempre por
  `code`» no tiene nada que ofrecer, y `cuota_agotada` es lo que hay que mirar en su lugar.
  Solo se deduce cuando no hay `code`, de modo que un `429` propio de VeriBai con su código
  nunca se confunde con el cupo de la clave.
- **`RetryPolicy.espera_excesiva()`**, que responde si la espera que pide el servidor es más
  larga de lo que el cliente está dispuesto a bloquear.

### Cambiado

- **Un `429` por cupo mensual agotado ya no se reintenta.** Antes se reintentaba cualquier
  `429`, así que agotar el cupo gastaba los cuatro intentos y unos tres segundos y medio para
  llegar al mismo error. Nada se había ejecutado, así que reintentar era *seguro*, pero no
  *útil*. Un *throttle* se sigue reintentando igual que siempre.
- **Un `Retry-After` ya no se recorta a `backoff_max`.** Recortarlo en silencio convertía un
  «espera 600 segundos» en una siesta de 20 y un segundo rechazo. Ahora `espera()` devuelve la
  cifra tal cual la envió el servidor y, cuando supera `backoff_max`, el cliente **deja de
  reintentar y lanza la excepción** con `retry_after` intacto: una espera así de larga es una
  decisión de quien llama, que es el único que sabe si le compensa. Es el único cambio de esta
  entrega que se puede notar desde fuera.

### Documentación

- **El cursor de paginación es opaco, y ahora el docstring lo dice entero.** El backend lo
  selló el 2026-09-22: era base64 legible y ahora es un token cifrado, ligado al inquilino, al
  *endpoint* y al entorno que lo emitió, y **caduca a las 24 horas**. Documentado que no se
  inspecciona ni se construye, que no se guarda entre ejecuciones (para reanudar, re-derive la
  posición con `fecha_inicio`/`fecha_fin`, nunca con un cursor almacenado) y que no se lleva de
  un *endpoint*, un entorno o una cuenta a otra. La lista de causas de `400 INVALID_CURSOR`
  estaba incompleta: faltaban «caducado» y «emitido para otro sitio». El cliente ya trataba el
  cursor como opaco, así que el sellado no rompió nada.
- **`Verdicto` explica las dos formas en que responde `GET /v1/facturas/{id}/estado`**, que es
  lo que más confusión causó durante las pruebas. Una factura registrada trae `estadoFactura` y
  **no** `estadoEnvio`; una en vuelo, y una rechazada (porque una factura rechazada nunca llega
  a ser una entidad registrada), traen `estadoEnvio` y **no** `estadoFactura`. Por eso
  `registrada` mira los dos campos y `rechazada` solo mira `estado_envio`. Verificado contra
  sandbox en los dos sistemas fiscales.
- **`ticketbai`: el cuerpo es *más plano* que el de VeriFactu, no plano.** El docstring decía
  «plano» a secas, y eso solo vale para `anular`. `crear` exige un `emisor` anidado (`nif` y
  `nombre`) y una lista `desglose` cuyas líneas son `baseImponible`/`tipoImpositivo`/`cuota`,
  no el `detalleDesglose`/`cuotaRepercutida` de VeriFactu.
- **`cuenta.obtener()` enumera los valores de `estadoCuenta`** y avisa de que
  `pago_pendiente` es una ventana de gracia, no un corte: es la semana posterior a un impago,
  durante la cual se sigue facturando y `facturacionActiva` sigue en `True`. Solo `suspendida`
  bloquea las llamadas que mutan, con un `402`; las lecturas no se bloquean en ningún estado.
  `desconocido` significa que no se pudo leer el estado, no que pase algo malo.
- Los nombres de los planes se renombraron en el backend el 2026-09-21 (`test` a `sandbox`,
  `minimum` a `esencial`, `premium` a `plataforma`, `enterprise` a `dedicado`). El cliente no
  fija ninguno: `plan` y `estadoCuenta` viajan tal cual, así que no hizo falta tocar código.
  Solo se actualizó un *fixture* de prueba que todavía decía `minimum`.

## [0.1.1] - 2026-09-18

### Cambiado

- **El texto de los mensajes de excepción y avisos cambia.** Se han eliminado las rayas (—)
  de toda la prosa del paquete, incluidos los mensajes que llegan al usuario, como el de
  `LiveEnvironmentWarning` y el de firma inválida de webhook. Los `code` y las clases de
  excepción no se tocan: si ramificas por `code`, como debes, esto no te afecta. Si haces
  coincidir texto de mensajes, sí.
- La descripción del paquete en PyPI pasa a `Official Python client for the VeriBai API:
  VeriFactu and TicketBAI invoice submission`.

### Documentación

- Toda la documentación en español se ha reescrito siguiendo la voz de marca de VeriBai.
- Corregido en `README.md`: un `409` en `crear` es un conflicto de **identidad**
  (`INVOICE_IDENTITY_CONFLICT`), no de sharding. `SHARDING_UNAVAILABLE` es un `503`.
- `CONTRIBUTING.md` afirmaba que el entorno `pypi` de GitHub no puede exigir aprobación en un
  repositorio privado con plan gratuito. Sí puede: la 0.1.0 esperó a que un revisor la
  aprobara. Documentado también que `Workflow permissions` tiene que estar en
  **Read and write**, o el job `tag` falla con `403` después de publicar en PyPI.

## [0.1.0] - 2026-09-18

Primera versión pública. Beta: la superficie de la API está completa y testeada, el entorno de
producción todavía no se ha ejercitado.

### Requisitos

- **Python 3.10–3.14**, probado en CI sobre Linux, macOS y Windows.
- Una única dependencia en tiempo de ejecución: `requests`. Esta biblioteca envía registros
  fiscales legalmente vinculantes, así que cada dependencia transitiva es superficie de ataque.

### Añadido

- `veribai.Client`, que cubre toda la superficie accesible con clave API de las dos APIs de
  VeriBai: 36 rutas entre VeriFactu, TicketBAI, la lectura de facturas, los registros de
  envío, la cuenta, la validación de NIF en el censo, los clientes secundarios, los
  dispositivos de Alta capacidad, los mandatos de representación, los webhooks y los
  documentos de cumplimiento.
- **Reintentos que distinguen un rechazo de un resultado desconocido.** Un `429` o un `503`
  documentado como seguro se reintentan siempre; un error de red se reintenta solo en las
  rutas que VeriBai reproduce por identidad, nunca donde un duplicado sería un segundo objeto
  real. Los `500` que la API documenta como reintentables (incluidos `DATABASE_ERROR` y
  `AUTH_ERROR`) se reintentan incluso en rutas no idempotentes, mientras que
  `CF_NOT_CONFIGURED` no se reintenta nunca: es un fallo de despliegue y seguirá ahí dentro de
  veinte segundos.
- **`esperar_verdicto()`**: hace *polling* hasta que la administración ha respondido de
  verdad, y modela `aceptada_con_errores` como estado terminal, porque no se resuelve solo.
- **`veribai.webhooks.parse_entrega()`**: verificación HMAC sobre los bytes crudos de la
  petición, en tiempo constante y sin deserializar nada antes de que pase la firma; expone el
  `idEntrega` determinista sobre el que deduplicar. Un receptor debe tolerar un evento al que
  no se suscribió: la suscripción puede cambiar sin que se redespliegue tu handler.
- **Serialización de `Decimal`/`date`/`time`** a los formatos exactos que definen los esquemas
  de la AEAT y de TicketBAI. `float` se rechaza para importes; los importes nunca se redondean
  en silencio.
- **QR siempre como bytes PNG**: se envía `Accept: image/png` y, si el cuerpo llega como
  texto base64, se decodifica igualmente.
- **Validación de NIF contra el censo de la AEAT**, con `nombre` obligatorio en cada entrada:
  una cadena suelta se rechaza en local, con un `ValueError` que explica el motivo, en vez de
  gastar una llamada del cupo para recibir un `400`. Es obligatorio incluso para un CIF, cuyo
  nombre la AEAT ignora, porque la caché del censo se indexa por `(nif, nombre)`. Ojo:
  `identificado` significa que el NIF **existe**, no que el nombre enviado sea correcto. Para
  un CIF la razón social real vuelve en `nombreCenso` y compararla es cosa tuya.
- **Excepciones tipadas para cada código de error documentado**, incluido el `403` sin
  `code` que en realidad significa «clave API desconocida» y no «sin permiso». Entre
  ellas: `XmlPersistError`, que separa las dos situaciones opuestas que comparte el
  `500 XML_PERSIST_ERROR` de TicketBAI: en `subsanar`/`anular` no se firmó ni se encoló nada y
  el reintento es correcto; en `crear` la factura **ya está firmada y el eslabón de la cadena
  sellado**, así que reintentar devuelve `409 INVOICE_SIGNING_IN_FLIGHT` indefinidamente y hace
  falta reparación manual. También `RepresentationSigningError` (`409 SIGNING_IN_PROGRESS`),
  `SignatureVerificationError` (la familia `SIGNATURE_*` de `representacion.verificar`) y
  `CertificateError` (`400 CERT_ERROR`, fichero `.p12` o contraseña incorrectos).
- Utilidades de paginación por cursor, con protección frente a un cursor que se repite.
- **Selección de entorno explícita y auditable.** El entorno se resuelve en un único orden:
  el argumento `environment=`, la variable `VERIBAI_ENVIRONMENT` y, como último recurso,
  `"test"`. Un `Client(api_key="...")` a secas es sandbox solo si esa variable no está
  definida, así que el `README.md` y los ejemplos pasan `environment=` de forma explícita:
  el argumento gana siempre, y es lo que hace que merezca la pena escribirlo. Un
  `environment=""` se rechaza en lugar de caer en la variable, por el mismo motivo por el que
  se rechaza una errata.
- `Client.origen_entorno` dice de dónde salió el entorno: el argumento, la variable o el
  valor por defecto. `entorno` dice *dónde* estás; esto dice *por qué*, que es lo que falta
  en una línea de log cuando el LIVE no lo eligió nadie por escrito.
- `LiveEnvironmentWarning` nombra quién eligió LIVE. Un `environment="live"` es alguien
  diciéndolo; un `VERIBAI_ENVIRONMENT=live` es un despliegue decidiéndolo por código que no
  menciona producción en ninguna parte, y el aviso es el único sitio donde eso consta.

### Documentación

- La documentación pública (`README.md`, `CONTRIBUTING.md`, `SECURITY.md`, este changelog y
  los ejemplos) está en español, que es el idioma de quienes presentan ante la AEAT y las
  haciendas forales. El código (docstrings, comentarios y mensajes de excepción) está en
  inglés.
- `cuenta.consumo()` documenta `observadoEn` y que el único aviso fiable de haber agotado el
  cupo es un `429`: la cifra se refresca por ciclos y puede ir minutos por detrás.

[1.3.0]: https://github.com/VeriBai/veribai-python-client/compare/v1.2.1...v1.3.0
[1.2.1]: https://github.com/VeriBai/veribai-python-client/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/VeriBai/veribai-python-client/compare/v1.1.1...v1.2.0
[1.1.1]: https://github.com/VeriBai/veribai-python-client/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/VeriBai/veribai-python-client/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/VeriBai/veribai-python-client/compare/v0.5.2...v1.0.0
[0.5.2]: https://github.com/VeriBai/veribai-python-client/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/VeriBai/veribai-python-client/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/VeriBai/veribai-python-client/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/VeriBai/veribai-python-client/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/VeriBai/veribai-python-client/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/VeriBai/veribai-python-client/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/VeriBai/veribai-python-client/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/VeriBai/veribai-python-client/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/VeriBai/veribai-python-client/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/VeriBai/veribai-python-client/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/VeriBai/veribai-python-client/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/VeriBai/veribai-python-client/releases/tag/v0.1.0
