# Seguridad

`dgt-cli` solo consulta fuentes públicas de la DGT y del NAP. No hay credenciales, sesiones,
tokens ni escritura en sistemas de la DGT.

## Reportar un problema

Abre un aviso privado en
<https://github.com/Jotis86/dgt_cli/security/advisories/new> o escribe a los mantenedores del
repositorio. No publiques datos personales en un issue.

## Datos locales

La cache (`~/.cache/dgt-cli`) guarda respuestas de las fuentes, incluidas las matrículas que hayas
consultado. Es local, se puede borrar con:

```bash
dgt cache clear
```

No la subas a Git ni la adjuntes a issues. El `.gitignore` excluye `.dgt-cache/` y `cache/`, pero
la ruta por defecto está fuera del repositorio.

## Alcance

- No se envían datos a terceros más allá de la propia consulta a la DGT/NAP.
- `watch --webhook` envía el JSON de las incidencias nuevas a la URL que indiques; úsalo solo con
  un endpoint de confianza.
- El MCP es de solo lectura; no expone comandos de escritura.
- Este proyecto no está afiliado a la DGT.
