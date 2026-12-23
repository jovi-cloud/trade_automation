# QORVEX — Autonomous Trading System (PySide6 Institutional Terminal)

**Descriptor**: Autonomous Trading System  
**Tagline**: Autonomy built on quantitative intelligence.

## Launch Instructions

From `C:\Users\jovin\Projects\ai_trading_desk` in PowerShell:

```powershell
.venv\Scripts\python.exe -m src.desktop_app
```
(Or directly `.venv\Scripts\python.exe -m src.qorvex_ui`, or `.\scripts\launch_nifty_desktop.ps1`.)

Legacy Tkinter fallback (retained during migration):
```powershell
.venv\Scripts\python.exe -m src.desktop_app --tk
```

## Architecture

- **Presentation Layer (`src/qorvex_ui/`)**: PySide6 (`6.12.1`) + PyQtGraph (`0.14.0`) institutional terminal with custom QSS design system, `QPainter` Precision Q mark, grouped sidebar, 6-KPI analytical strip, interactive crosshair price/equity charts, and 10 screens.
- **Application Boundary (`src/desktop_app/boundary.py`, `composition.py`, `models.py`)**: Unchanged authoritative boundary wrapping `LivePaperApplication`, `OperationalFeedHealthMonitor`, `SingleInstanceCollectorLock`, `SqliteOptionsPaperRepository`, `BrokerOrderLedger`, and `src.desk_ops.analytics`.
- **Safety Invariants**: `REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`.
