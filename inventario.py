"""Entry point for source execution and PyInstaller."""

if __name__ == "__main__":
    import sys

    if "--smoke-test" in sys.argv:
        from inventario_app.diagnostics import main
    else:
        from inventario_app.gui import main

    raise SystemExit(main())
