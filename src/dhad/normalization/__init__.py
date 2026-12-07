"""Arabic text normalization: named, toggleable, idempotent steps grouped into profiles.

The public functions are re-exported from the top-level ``dhad`` package. This
package deliberately re-exports nothing itself, so its submodules
(``steps``, ``profiles``, ``api``) are never shadowed by functions with the
same name (DECISIONS.md ADR-0014).
"""
