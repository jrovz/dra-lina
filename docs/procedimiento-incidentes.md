# Procedimiento ante incidentes de seguridad con datos personales

Consultorio de la Dra. Lina María Valencia Arias. Ley 1581 de 2012, art. 17 lit. n) y art. 18 lit. k): el responsable y el encargado deben informar a la Superintendencia de Industria y Comercio (SIC) cuando se violen los códigos de seguridad y haya riesgos en la administración de la información de los titulares.

> ⚖️ **Pendiente de revisión por el abogado:** el plazo y el canal para reportar a la SIC (abajo, paso 4) y el texto del aviso a los titulares.

## Qué es un incidente

Cualquier hecho que comprometa la confidencialidad, integridad o disponibilidad de datos de pacientes o responsables legales. Por ejemplo:

- alguien entra al panel sin autorización, o se filtra una contraseña o una clave del servidor;
- se pierde o se roba un equipo o una USB con datos o con la clave privada de las copias;
- una copia de la base de datos queda expuesta en internet;
- se envían por error datos de un paciente a otra persona;
- se borran o se dañan datos y no se pueden recuperar.

## Quién actúa

| Rol | Persona | Contacto |
|---|---|---|
| Responsable del tratamiento | Dra. Lina María Valencia Arias | *(pendiente)* |
| Soporte técnico | *(pendiente)* | *(pendiente)* |
| Asesor legal | *(pendiente)* | *(pendiente)* |

## Pasos

### 1. Contener (en las primeras horas)

- Cambiar las contraseñas afectadas: usuarios del panel (`flask create-admin --username X --reset-password`), base de datos y acceso SSH.
- Si se filtró `JWT_SECRET_KEY` o `SECRET_KEY`, cambiarlas en `/etc/dra-lina/backend.env` y reiniciar el backend: todas las sesiones se cierran.
- Si se filtraron claves de servicios externos (OpenAI, correo), revocarlas en el proveedor.
- Si el servidor está comprometido, apagarlo o aislarlo antes de investigar. **No borrar logs**: son la evidencia.
- Si se perdió la clave privada de las copias, generar una nueva (ver `deploy/README.md`), cambiar `BACKUP_AGE_RECIPIENT` y borrar las copias cifradas con la clave anterior.

### 2. Registrar

Abrir un registro del incidente (puede ser un documento) y anotar desde el principio:

- fecha y hora en que se detectó, y quién lo detectó;
- qué pasó y cómo se descubrió;
- qué se hizo para contenerlo y cuándo.

Fuentes útiles: el log de auditoría del backend (`journalctl -u <servicio del backend> | grep audit`), que registra las acciones sobre pacientes con ids y usuario; los logs de Nginx; y el historial de accesos SSH (`last`, `journalctl -u ssh`).

### 3. Evaluar

- ¿Qué datos se vieron afectados? Datos de contacto, documentos, datos de salud (motivo de consulta), datos de menores.
- ¿De cuántos titulares? Obtener la lista de ids desde el log o la base de datos.
- ¿Qué riesgo hay para ellos? Suplantación, discriminación o exposición de datos de salud. Los datos de salud y de menores son sensibles: el riesgo se considera alto.

### 4. Reportar a la SIC

Reportar el incidente en el Registro Nacional de Bases de Datos (RNBD), sección de reporte de incidentes, dentro de los **15 días hábiles** siguientes a su detección ⚖️. Se reporta aunque la investigación no haya terminado; luego se complementa.

### 5. Avisar a los titulares

Si el incidente afecta datos sensibles o puede causarles un daño, avisar a los titulares afectados (o a sus representantes, si son menores) por el canal de contacto que dejaron:

- qué pasó y qué datos suyos se vieron afectados;
- qué hizo el consultorio para contenerlo;
- qué pueden hacer ellos (por ejemplo, desconfiar de mensajes que pidan datos en nombre del consultorio);
- a quién pueden escribir para preguntar.

### 6. Cerrar y aprender

- Anotar la causa y las medidas para que no se repita.
- Si hubo que restaurar una copia de seguridad, volver a suprimir a los pacientes que se suprimieron después de la fecha de la copia (ver `deploy/README.md`).
- Guardar el registro del incidente junto con la prueba de los avisos enviados.

## Prevención

- Contraseñas largas y distintas para el panel; nadie comparte usuario.
- Acceso SSH solo con llave, no con contraseña.
- Copias de seguridad cifradas y prueba de restauración cada 3 meses.
- Revisar cada mes que las copias y la purga se estén ejecutando (`systemctl list-timers 'dra-lina-*'`).
