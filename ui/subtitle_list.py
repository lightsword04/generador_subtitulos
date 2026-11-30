"""Widget de tabla editable optimizado para listas grandes de subtítulos."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from core.models import Segment


class SubtitleListWidget(QTableWidget):
    """Tabla editable de subtítulos con ID, inicio (ms), fin (ms) y texto."""

    segments_changed = Signal(list)
    segment_edited = Signal(int, object)
    segment_selected = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(0, 4, parent)
        self._segments: list[Segment] = []
        self._updating = False

        self.setHorizontalHeaderLabels(["ID", "Inicio (ms)", "Fin (ms)", "Texto"])
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

        header = self.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.setColumnWidth(0, 55)
        self.setColumnWidth(1, 90)
        self.setColumnWidth(2, 90)

        self.itemChanged.connect(self._on_item_changed)
        self.currentCellChanged.connect(self._on_current_cell_changed)

    def set_segments(self, segments: list[Segment]) -> None:
        """Carga una lista de segmentos sin repintados intermedios ni recálculos O(N²)."""
        self._updating = True
        self.setUpdatesEnabled(False)
        self.blockSignals(True)
        try:
            self._segments = list(segments)
            self.setRowCount(len(self._segments))
            for row, seg in enumerate(self._segments):
                id_item = QTableWidgetItem(str(seg.id))
                id_item.setFlags(id_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                start_item = QTableWidgetItem(str(seg.start_ms))
                end_item = QTableWidgetItem(str(seg.end_ms))
                text_item = QTableWidgetItem(seg.text)

                self.setItem(row, 0, id_item)
                self.setItem(row, 1, start_item)
                self.setItem(row, 2, end_item)
                self.setItem(row, 3, text_item)
        finally:
            self.blockSignals(False)
            self.setUpdatesEnabled(True)
            self._updating = False

    def update_row_text(self, row: int, text: str) -> None:
        """Actualiza el texto de una sola fila en O(1) sin disparar señales."""
        if not (0 <= row < len(self._segments)):
            return
        self._segments[row].text = text
        item = self.item(row, 3)
        if item is not None and item.text() != text:
            self._updating = True
            self.blockSignals(True)
            try:
                item.setText(text)
            finally:
                self.blockSignals(False)
                self._updating = False

    def segments(self) -> list[Segment]:
        """Devuelve la lista de segmentos actuales de la tabla."""
        return list(self._segments)

    def _on_current_cell_changed(self, row: int, _col: int, _prev_row: int, _prev_col: int) -> None:
        if 0 <= row < len(self._segments):
            self.segment_selected.emit(row)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating:
            return
        row = item.row()
        col = item.column()
        if not (0 <= row < len(self._segments)):
            return

        seg = self._segments[row]
        if col == 1:
            try:
                seg.start_ms = max(0, int(item.text().strip()))
                if seg.end_ms < seg.start_ms:
                    seg.end_ms = seg.start_ms
            except ValueError:
                self._updating = True
                item.setText(str(seg.start_ms))
                self._updating = False
                return
        elif col == 2:
            try:
                seg.end_ms = max(seg.start_ms, int(item.text().strip()))
            except ValueError:
                self._updating = True
                item.setText(str(seg.end_ms))
                self._updating = False
                return
        elif col == 3:
            seg.text = item.text()

        self.segment_edited.emit(row, seg)
        self.segments_changed.emit(self._segments)
