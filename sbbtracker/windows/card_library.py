"""The card library: every character, treasure and spell in the pool, grouped by tier, filtered by type, tribe
and keyword. Hovering a card shows it in full. Used as a tab in the tracker and as a panel on the in-game overlay."""
import re

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from sbbtracker.languages import tr
from sbbtracker.utils import asset_utils
from sbbtracker.windows.board_comps import BoardComp
from sbbtracker.windows.constants import default_bg_color, primary_color

TYPES = ("Character", "Treasure", "Spell")
KEYWORD_NAMES = {"LastBreath": "Last Breath"}
tile_size = (185, 280)  # unscaled, like the board comps
tile_scale = .6
name_height = 50  # the name under the art, in unscaled pixels
preview_scale = 1.3


def split(value):
    """ 'Good - Animal' -> ['Good', 'Animal'] (empty cells are NaN in the card file) """
    return [part.strip() for part in value.split(" - ") if part.strip()] if isinstance(value, str) else []


def load_cards():
    cards = []
    for _, row in asset_utils.cardfile_df.iterrows():
        if row["InPool"] and row["Golden or regular"] == "Regular" and row["Type"] in TYPES:
            cards.append({
                "id": row["Id"], "name": row["Name"], "type": row["Type"], "tier": int(row["Level"]),
                "attack": int(row["Attack"]), "health": int(row["Health"]),
                "text": row["Game Text"] if isinstance(row["Game Text"], str) else "",
                # the spell subtypes (RandomSpell, BrawlSpell, ...) aren't tribes
                "tribes": [subtype for subtype in split(row["Subtypes"]) if not subtype.endswith("Spell")],
                "keywords": [KEYWORD_NAMES.get(keyword, keyword) for keyword in split(row["Keywords"])],
            })
    return sorted(cards, key=lambda card: (card["tier"], TYPES.index(card["type"]), card["name"]))


def card_html(text):
    """ The card file runs a card's parts together ('<b>Flying</b>At the start...', '...permanently.<b>Quest:</b>');
    put each on its own line """
    return re.sub(r"</b>(?=[A-Z])", "</b><br>", re.sub(r"\.(?=[A-Z<])", ".<br>", text))


def matches(card, type_=None, tier=None, tribe=None, keyword=None):
    """ Whether the card passes the filters; None means any """
    return ((type_ is None or card["type"] == type_) and (tier is None or card["tier"] == tier)
            and (tribe is None or tribe in card["tribes"]) and (keyword is None or keyword in card["keywords"]))


class CardTile(BoardComp):
    """ One card, drawn the way the board comps draw it """

    def __init__(self, parent, card, scale=tile_scale, show_name=True):
        super().__init__(parent)
        self.card = card
        self.scale = scale
        self.show_name = show_name
        height = tile_size[1] if show_name else tile_size[1] - name_height
        self.setFixedSize(int(tile_size[0] * scale), int(height * scale))

    def get_image_location(self, position: int):
        return 5, 0

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        painter.scale(self.scale, self.scale)
        location = self.get_image_location(0)
        pixmap = QPixmap(asset_utils.get_card_art(self.card["id"]))
        if self.card["type"] == "Character":
            self.draw_character(painter, location, pixmap, self.card["tribes"], False)
            self.update_card_stats(painter, 0, str(self.card["health"]), str(self.card["attack"]))
        else:
            painter.drawPixmap(*location, pixmap)
        if self.show_name:
            font = QFont("Roboto")
            font.setPixelSize(22)
            painter.setFont(font)
            painter.setPen(QColor("white"))
            painter.drawText(QRect(0, tile_size[1] - name_height, tile_size[0], name_height),
                             Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.card["name"])


class CardPreview(QFrame):
    """ The full card, shown beside the card under the mouse """

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowFlags(Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("preview")
        self.setStyleSheet(f"QFrame#preview {{background-color: {default_bg_color}; border: 2px solid {primary_color};"
                           f" border-radius: 8px;}}")
        self.art = None
        self.name = QLabel()
        self.name.setStyleSheet("font-size: 22px; font-weight: bold;")  # the app theme overrides setFont
        self.details = QLabel()
        self.details.setWordWrap(True)
        self.details.setStyleSheet("font-size: 15px;")
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.RichText)
        self.text.setStyleSheet("font-size: 16px;")
        self.text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        text_column = QVBoxLayout()
        text_column.addWidget(self.name)
        text_column.addWidget(self.details)
        text_column.addSpacing(8)
        text_column.addWidget(self.text, 1)
        text_widget = QWidget()
        text_widget.setFixedWidth(300)
        text_widget.setLayout(text_column)
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(12, 12, 12, 12)
        self.layout.addWidget(text_widget)

    def show_card(self, tile: CardTile):
        card = tile.card
        if self.art is not None:
            self.art.deleteLater()
        self.art = CardTile(self, card, preview_scale, show_name=False)
        self.layout.insertWidget(0, self.art, alignment=Qt.AlignTop)
        self.name.setText(card["name"])
        self.details.setText("<br>".join(filter(None, [
            f"{tr('Tier')} {card['tier']} {tr(card['type'])}" +
            (f" · {card['attack']}/{card['health']}" if card["type"] == "Character" else ""),
            " · ".join(card["tribes"]),
            "<b>" + " · ".join(card["keywords"]) + "</b>" if card["keywords"] else ""])))
        self.text.setText(card_html(card["text"]))
        self.adjustSize()

        # beside the tile, on whichever side has room, kept on the screen
        screen = tile.screen().availableGeometry()
        pos = tile.mapToGlobal(QPoint(tile.width() + 10, 0))
        if pos.x() + self.width() > screen.right():
            pos = tile.mapToGlobal(QPoint(-self.width() - 10, 0))
        pos.setY(max(screen.top(), min(pos.y(), screen.bottom() - self.height())))
        self.move(pos)
        self.show()


class CardLibrary(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.cards = load_cards()

        filter_row = QHBoxLayout()
        self.filters = {}
        options = {
            "type_": (tr("Type"), [(tr(type_ + "s"), type_) for type_ in TYPES]),
            "tier": (tr("Tier"), [(str(tier), tier) for tier in sorted({card["tier"] for card in self.cards})]),
            "tribe": (tr("Tribe"), [(tribe, tribe) for tribe in sorted({t for c in self.cards for t in c["tribes"]})]),
            "keyword": (tr("Keyword"),
                        [(word, word) for word in sorted({k for c in self.cards for k in c["keywords"]})]),
        }
        for key, (label, values) in options.items():
            box = QComboBox()
            box.setMinimumWidth(110)
            box.addItem(tr("All"), None)
            for text, value in values:
                box.addItem(text, value)
            box.currentIndexChanged.connect(self.refresh)
            filter_row.addWidget(QLabel(label))
            filter_row.addWidget(box)
            self.filters[key] = box
        filter_row.addStretch()
        self.count = QLabel()
        filter_row.addWidget(self.count)

        # tiles are made once; refresh() only moves them between the tier sections
        self.spare = QWidget(self)
        self.spare.hide()
        self.tiles = [CardTile(self.spare, card) for card in self.cards]
        self.preview = CardPreview(self)
        for tile in self.tiles:
            tile.installEventFilter(self)  # hovering shows the preview
        self.content = QWidget()
        self.sections = QVBoxLayout(self.content)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.content)
        self.scroll.viewport().installEventFilter(self)  # re-flow the tiles when the visible width changes
        self.columns = 0

        layout = QVBoxLayout(self)
        layout.addLayout(filter_row)
        layout.addWidget(self.scroll)
        self.refresh()

    def column_count(self):
        return max(1, (self.scroll.viewport().width() - 20) // (self.tiles[0].width() + 6))

    def refresh(self):
        self.columns = self.column_count()
        for tile in self.tiles:
            tile.setParent(self.spare)
        while self.sections.count():
            item = self.sections.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        wanted = {key: box.currentData() for key, box in self.filters.items()}
        shown = [tile for tile in self.tiles if matches(tile.card, **wanted)]
        for tier in sorted({tile.card["tier"] for tile in shown}):
            header = QLabel(f"{tr('Tier')} {tier}")
            header.setFont(QFont("Roboto", 14, QFont.Bold))
            self.sections.addWidget(header)
            grid_widget = QWidget()
            grid = QGridLayout(grid_widget)
            grid.setSpacing(6)
            grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            for i, tile in enumerate(tile for tile in shown if tile.card["tier"] == tier):
                grid.addWidget(tile, i // self.columns, i % self.columns)
                tile.show()
            self.sections.addWidget(grid_widget)
        if not shown:
            self.sections.addWidget(QLabel(tr("No cards match these filters")))
        self.sections.addStretch()
        self.count.setText(f"{len(shown)} {tr('cards')}")

    def eventFilter(self, watched, event):
        if isinstance(watched, CardTile):
            if event.type() == QEvent.Enter:
                self.preview.show_card(watched)
            elif event.type() == QEvent.Leave:
                self.preview.hide()
        elif event.type() == QEvent.Resize and self.column_count() != self.columns:
            self.refresh()
        return False

    def hideEvent(self, event):
        self.preview.hide()  # e.g. the overlay panel closed while a card was hovered
        super().hideEvent(event)
