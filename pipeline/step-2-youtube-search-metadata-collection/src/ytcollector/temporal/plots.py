"""Gráficos PNG (matplotlib) das séries mensais.

Cada gráfico mostra uma série só (um recorte), então não tem legenda: o título
diz o que é. Cores da paleta de referência da skill de visualização (azul para a
série, tinta neutra para texto, eixos e anotações).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

SURFACE = "#fcfcfb"
TEXT_PRIMARY = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
GRID = "#e6e5e0"
SERIES = "#2a78d6"
ANNOTATION = "#52514e"

RECORTE_LABELS = {
    "raw": "Vídeos brutos",
    "lang": "Pré-filtro de idioma",
    "lang_context": "Pré-filtro de idioma + filtro de contexto",
}
ENGAGEMENT_LABELS = {"views": "Visualizações", "likes": "Curtidas", "comentarios": "Comentários"}

_RC = {
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT_SECONDARY,
    "axes.titlecolor": TEXT_PRIMARY,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.grid": True,
    "axes.grid.axis": "y",
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "xtick.color": TEXT_SECONDARY,
    "ytick.color": TEXT_SECONDARY,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "ytick.left": False,
    "font.size": 10,
    "savefig.dpi": 150,
    "savefig.facecolor": SURFACE,
}


def compact_number(value: float, _pos: int | None = None) -> str:
    """1234 -> '1,2 mil'; 3_400_000 -> '3,4 mi' (vírgula decimal)."""
    for limit, suffix in ((1e9, " bi"), (1e6, " mi"), (1e3, " mil")):
        if abs(value) >= limit:
            text = f"{value / limit:.1f}".rstrip("0").rstrip(".")
            return text.replace(".", ",") + suffix
    return f"{value:.0f}"


def _x(index: pd.PeriodIndex) -> pd.DatetimeIndex:
    return index.to_timestamp()


def _style_axis(ax: plt.Axes, index: pd.PeriodIndex) -> None:
    ax.yaxis.set_major_formatter(FuncFormatter(compact_number))
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
    ax.set_ylim(bottom=0)
    years = index[-1].year - index[0].year + 1 if len(index) else 1
    ax.xaxis.set_major_locator(mdates.YearLocator(base=1 if years <= 14 else 2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.margins(x=0.01)


def _title(fig: plt.Figure, title: str, subtitle: str | None) -> float:
    """Título e subtítulo alinhados à esquerda no topo. Devolve o topo livre
    (fração da figura) para o `tight_layout`."""
    height = fig.get_figheight()
    fig.text(0.012, 1 - 0.12 / height, title, ha="left", va="top", fontsize=12, fontweight="bold",
             color=TEXT_PRIMARY)
    if subtitle:
        fig.text(0.012, 1 - 0.40 / height, subtitle, ha="left", va="top", fontsize=9, color=TEXT_SECONDARY)
        return 1 - 0.62 / height
    return 1 - 0.40 / height


def plot_monthly(
    series: pd.Series,
    path: Path,
    *,
    title: str,
    subtitle: str | None = None,
    ylabel: str = "",
    marked_months: pd.PeriodIndex | None = None,
    marked_label: str = "",
    vline: pd.Period | None = None,
    vline_label: str = "",
) -> None:
    """Linha mensal de uma série (índice PeriodIndex mensal).

    `marked_months`: meses destacados com um marcador vazado (ex.: janelas
    possivelmente truncadas). `vline`: linha vertical tracejada (ex.: início da
    coleta)."""
    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(11, 4.2))
        x = _x(series.index)
        ax.plot(x, series.to_numpy(), color=SERIES, linewidth=2, solid_joinstyle="round")
        _style_axis(ax, series.index)
        ax.set_ylabel(ylabel)
        if marked_months is not None and len(marked_months):
            marked = series.reindex(marked_months).dropna()
            if len(marked):
                ax.scatter(
                    _x(marked.index), marked.to_numpy(), s=36, facecolor=SURFACE, edgecolor=ANNOTATION,
                    linewidth=1.5, zorder=3,
                )
                ax.annotate(
                    f"○ {marked_label} ({len(marked)} meses)", xy=(0.995, 1.02), xycoords="axes fraction",
                    ha="right", va="bottom", fontsize=8.5, color=TEXT_SECONDARY,
                )
        if vline is not None:
            ax.axvline(vline.to_timestamp(), color=ANNOTATION, linewidth=1, linestyle=(0, (4, 3)))
            ax.annotate(
                vline_label, xy=(vline.to_timestamp(), 1), xycoords=("data", "axes fraction"),
                xytext=(4, -2), textcoords="offset points", ha="left", va="top", fontsize=8.5,
                color=TEXT_SECONDARY,
            )
        top = _title(fig, title, subtitle)
        fig.tight_layout(rect=(0, 0, 1, top))
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path)
        plt.close(fig)


def plot_engagement(df: pd.DataFrame, path: Path, *, title: str, subtitle: str | None = None) -> None:
    """Três painéis empilhados (views, likes, comentários), mesmo eixo x, cada um
    com a própria escala."""
    with plt.rc_context(_RC):
        fig, axes = plt.subplots(3, 1, figsize=(11, 8), sharex=True)
        x = _x(df.index)
        for ax, (metric, label) in zip(axes, ENGAGEMENT_LABELS.items()):
            ax.plot(x, df[metric].to_numpy(), color=SERIES, linewidth=2, solid_joinstyle="round")
            _style_axis(ax, df.index)
            ax.set_title(label, loc="left", fontsize=10, color=TEXT_PRIMARY)
        top = _title(fig, title, subtitle)
        fig.tight_layout(rect=(0, 0, 1, top))
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path)
        plt.close(fig)
