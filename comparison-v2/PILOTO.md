# Piloto del segundo experimento

El bloque usa la instancia SymPy `test_inverse`, con Core-V1, BMAD completo y BMAD solo `build`, en ese orden. El controlador abre un operador nuevo `gpt-6.2-sol` con esfuerzo `medium` por intento. `--listar` muestra el orden sin abrir sesiones ni preparar una corrida.

## PowerShell

Desde la raíz del repositorio en `preparacion-v2`, con Docker iniciado, Codex CLI 0.166.0, FeatureBench 0.3.0 en `.venv` y `gh` autenticado:

```powershell
$py = Join-Path $PWD '.venv/Scripts/python.exe'
$diag = Join-Path $env:LOCALAPPDATA 'experimento-v2/diagnostico-evaluador-sympy'
gh auth status --hostname github.com
if ($LASTEXITCODE -ne 0) { throw 'Se requiere una sesión de GitHub CLI' }
docker build --network none --file comparison-v2/Dockerfile.piloto --tag experimento-v2-sympy:0.166.0 comparison-v2
if ($LASTEXITCODE -ne 0) { throw 'Falló la construcción del ejecutor' }
if (!(Test-Path -LiteralPath (Join-Path $diag 'diagnostico.json'))) {
    & $py -B comparison-v2/evaluacion.py --diagnostico-sympy $diag
    if ($LASTEXITCODE -ne 0) { throw 'Falló el diagnóstico de FeatureBench' }
}
$ref = Join-Path $diag 'referencia-privada.json'
$prohibidos = Join-Path $diag 'prohibidos.txt'
& $py -B comparison-v2/iniciar_operador.py --bloque piloto --referencia-privada $ref --prohibidos $prohibidos --listar
if ($LASTEXITCODE -ne 0) { throw 'No se pudo listar el piloto' }
& $py -B comparison-v2/iniciar_operador.py --bloque piloto --referencia-privada $ref --prohibidos $prohibidos
```

La imagen usa la base Linux `comparison-pilot-codex:0.166.0` del primer experimento. El diagnóstico de FeatureBench evalúa la referencia y el parche neutro fuera del piloto. Los originales quedan en `%LOCALAPPDATA%\experimento-v2`. El controlador sube la evidencia pública a `evidencia-v2-piloto` después de cerrar cada corrida y abre el PR de evidencia después de cerrar el bloque.

Para abrir una sola corrida, reemplaza `--bloque piloto` por uno de estos identificadores posicionales, conservando `--referencia-privada` y `--prohibidos`:

- `v2-piloto-1-core`
- `v2-piloto-2-bmad-completo`
- `v2-piloto-3-bmad-build`

Al cerrar el intento, el operador califica la lista de observaciones antes de la evaluación. Si termina sin calificar, una sesión nueva recibe la misma lista. Si todavía queda pendiente, repetir el comando de lanzamiento solicita la calificación del intento guardado. Si una falla técnica detiene el bloque, `--repetir-falla-tecnica` reanuda únicamente después de que el investigador autorice repetir. Las corridas publicadas se saltan al continuar un bloque.
