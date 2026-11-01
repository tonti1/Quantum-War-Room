# Quantum War Room V3.4

Auditoría y correcciones del 1 de noviembre de 2026: [AUDITORIA_2026-11-01.md](AUDITORIA_2026-11-01.md).
Incluye respaldo, pruebas, límites estadísticos y verificación de conservación.

Investigación cuantitativa exploratoria de tres familias de señales intradía Nasdaq para una cuenta de fondeo simulada.

**Componentes**: Streamlit (`app.py`), trabajo por misión (`worker.py`), supervisor persistente (`autonomous_campaign.py`), regulador Gemini (`gemini_quota.py`), fórmulas simbólicas auditables (`symbolic_formulas.py`), backtests Python (`engine.py`), Strategy Vault/SQLite, cronología de pruebas y Obsidian.

**Instalación**: lee `NOVEDADES_V34.md`. El instalador de Windows es `INSTALAR_V34.bat` (extraer FUERA de la carpeta de tradingBot). Para probar: `python -m pytest -q`.

**Advertencia**: no hay trading en vivo, no se garantiza rentabilidad y FundingPips Zero todavía se simula parcialmente. Una candidata WFA no significa estrategia rentable validada. El holdout final sigue sellado mientras la campaña busca alternativas.
