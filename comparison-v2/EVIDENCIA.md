# Evidencia del segundo experimento

Este documento fija dónde se guarda cada archivo y cuándo se sube. Lo aplica el controlador que construye el
preparador. El operador no publica evidencia ni ve los resultados.

## Separación con el primer experimento

| | Primer experimento | Segundo experimento |
|---|---|---|
| Carpeta | `comparison/` | `comparison-v2/` |
| Evidencia | `comparison/evidence/` | `comparison-v2/evidence/` |
| Nombres de las corridas | `T1-3-core-20261221-214014` | `v2-t1-3-core` |
| Planilla | `comparison/ejecuciones.csv` | `comparison-v2/evidence/resumen.csv` |
| Muestra | `comparison/muestra-formal-v1.json` | `comparison-v2/muestra.json` |
| Semilla | 2026 | 2027 |
| Etiqueta de Git | `muestra-formal-v1` | `muestra-formal-v2` |

- No cambies nada dentro de `comparison/`. Sus scripts se pueden ejecutar desde ahí. Si uno necesita cambios,
  cópialo a `comparison-v2/` y modifica la copia.
- Core-V1 está en la raíz del repositorio (`AGENTS.md`, `.codex/`, `.framework/`, `src/` y otros). Ambos
  experimentos lo evalúan, así que tampoco se cambia.
- Los resultados de los dos experimentos no se juntan en una misma tabla ni en una misma prueba estadística.

## Orden de carpetas

Cada tarea tiene una carpeta con seis corridas, y cada corrida tiene de uno a tres intentos.

```text
comparison-v2/evidence/
├── INDICE.md                      enlaces a todo y estado de cada corrida
├── resumen.csv                    una fila por intento
├── piloto/                        las tres corridas del piloto, con el mismo orden interno
├── t1/
│   ├── enunciado.md               texto entregado, igual para los tres tratamientos
│   ├── v2-t1-1-bmad-build/        posición sorteada y tratamiento
│   │   ├── corrida.json           intento principal, total de tokens, duración y estado
│   │   ├── intento-1/
│   │   └── intento-2/             solo si el primero se saltó agentes
│   ├── v2-t1-2-core/
│   └── ...                        hasta v2-t1-6
└── t2/ ... t8/
```

Los tratamientos se escriben `core`, `bmad-completo` y `bmad-build`. El número después de la tarea es la posición
en `orden.csv`. Una falla técnica se guarda junto a los intentos como `falla-1/`, con `motivo.json` y las trazas que
existan. No cuenta como intento.

Cada `intento-N/` contiene:

| Archivo | Contenido |
|---|---|
| `entradas/` | Texto literal con que se inició cada sesión, un archivo por sesión |
| `trazas/` | Trazas saneadas, con tres archivos por sesión |
| `documentos/` | Documentos que produjo el sistema: plan, requisitos, diseño, historias, informes |
| `respuestas-operador.csv` | Hora, agente, pedido, tipo elegido y texto enviado |
| `proceso.json` | Lista de sesiones, subagentes, documentos y aprobaciones, y la decisión del operador con su motivo |
| `tokens.csv` | Una fila por hilo: rol, entrada, entrada en caché, salida y total |
| `duracion.json` | Tiempo activo, tiempo de reloj y espera del operador |
| `config.toml` y `herramientas.json` | Configuración efectiva y herramientas disponibles al iniciar |
| `entorno.json` | Versiones, commit del código, imagen, modelos, esfuerzos e identificadores de sesión |
| `product.patch` | Cambio de código evaluado |
| `resultado.json` | Conteos F2P y P2P y si quedó resuelta, sin nombres de pruebas |

## Nombres de las trazas

Cada sesión principal se publica por separado. Los subagentes quedan dentro de la traza de la sesión que los abrió.

| Tratamiento | Trazas esperadas |
|---|---|
| `core` | `01-orquestador` |
| `bmad-completo` | `01-analisis`, `02-producto`, `03-arquitectura`, `04-historias`, y luego `05-historia-1`, `06-historia-2`, según cuántas haya |
| `bmad-build` | `01-build` |
| Todos | `operador` |

De cada una salen tres archivos: `.jsonl.gz` con la traza completa, `.md` para leerla y `.json` con los hashes, los
conteos y los tokens por hilo. Ejemplo:

```powershell
python -I comparison/publicar_trazas.py <original.jsonl> `
  comparison-v2/evidence/t1/v2-t1-2-core/intento-1/trazas --nombre 01-orquestador `
  --host $env:COMPUTERNAME --prohibidos <lista-privada.txt> --copia <checkout> --commit <commit-inicial>
```

## Cuándo se sube

1. **Originales.** Cada corrida guarda sus trazas originales en `%LOCALAPPDATA%\experimento-v2\<corrida>\`, fuera del
   repositorio. No se borran ni se modifican hasta terminar el informe.
2. **Al cerrar una corrida.** El controlador evalúa todos sus intentos, publica la evidencia en la carpeta que
   corresponde y actualiza `INDICE.md` y `resumen.csv`. Hace un commit por corrida y lo sube.
3. **Rama.** Hay una por tarea, llamada `evidencia-v2-t1` hasta `evidencia-v2-t8`. El piloto usa
   `evidencia-v2-piloto`. Nunca se sube directo a `main`.
4. **Al cerrar una tarea.** Se abre un PR con sus seis corridas. El investigador lo revisa y lo fusiona antes de
   empezar la tarea siguiente.

La carpeta del operador y las copias de los tratamientos están fuera del repositorio. Así, ninguna corrida puede leer
los resultados anteriores.

## Comprobaciones antes de cada commit

- Cada intento tiene todos los archivos de la tabla. Si uno no existe, `corrida.json` dice cuál falta y por qué.
- La suma de `tokens.csv` coincide con los tokens de las trazas del tratamiento. Los del operador van aparte.
- El hash de cada original coincide con el que guarda su archivo `.json`.
- El publicador aceptó todas las trazas. Si bloquea una, no lo desactives ni borres la línea: deja el original en
  la carpeta privada, marca la traza como pendiente e informa el motivo sin copiar el valor.
- No hay credenciales, datos de la cuenta, soluciones, nombres de pruebas ocultas ni informes completos del evaluador.
- Ningún archivo supera 50 MB. Si alguno lo hace, detente e informa.
- El commit solo toca `comparison-v2/evidence/`.
