"""Read-only HUD overview. Historical samples never supply current readings."""
from time import monotonic

from PySide6.QtCore import Qt, QPointF, QTimer, QSettings, QByteArray
from PySide6.QtGui import QColor, QPainter, QPen, QGuiApplication
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QMessageBox, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QCheckBox,
                               QPushButton, QMenu, QScrollArea, QVBoxLayout, QWidget)

from .hud_history import FIELDS, show_history
from .flight_advice import recommend
from . import ship_preflight, ship_postflight, mission_lifecycle
from .manual_awareness import LABELS, TTL, load_limits, MIN_LIMITS
from .fuel_advisor import CRITICAL
from .theme import COLORS
from .wheel_guard import PageIntegerSpinBox, PageComboBox
from . import warning_presets as presets


def label(text='', heading=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    if heading:
        widget.setProperty('ink','accent');widget.setStyleSheet('font-weight: bold;')
    return widget


class Trace(QWidget):
    """One slot per review. Break the line at unreported values."""
    def __init__(self):
        super().__init__()
        self.values = ()
        self.setMinimumSize(120, 44)
        self.setToolTip('0–100% by screenshot review, oldest to newest. Gaps indicate missing readings.')

    def set_values(self, values):
        if self.values != values:
            self.values = values
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), QColor(COLORS['surface']))
            painter.setPen(QPen(QColor(COLORS['border']), 1))
            painter.drawLine(0, self.height()//2, self.width(), self.height()//2)
            painter.setPen(QPen(QColor(COLORS['accent']), 2))
            previous = None
            for i, value in enumerate(self.values):
                if value is None:
                    previous = None
                    continue
                point = QPointF(4+(self.width()-8)*i/max(1,len(self.values)-1),
                                4+(self.height()-8)*(100-value)/100)
                if previous is not None:
                    painter.drawLine(previous, point)
                painter.drawEllipse(point, 2, 2)
                previous = point
        finally:
            painter.end()


class ShipStatus(QDialog):
    def __init__(self, owner, settings_path=None):
        super().__init__(owner)
        self.owner = owner
        self.compact = False
        self.settings = (QSettings(str(settings_path), QSettings.Format.IniFormat)
                         if settings_path is not None else None)
        self.saved_geometry = {}
        self.opacity = {False: 100, True: 100}
        self.switching = False
        if self.settings is not None:
            for compact, key in ((False, 'full'), (True, 'compact')):
                geometry = self.settings.value(key+'/geometry')
                if isinstance(geometry, QByteArray) and 0 < geometry.size() <= 4096:
                    self.saved_geometry[compact] = geometry
                try:
                    amount = int(self.settings.value(key+'/opacity', 100))
                    if 40 <= amount <= 100:
                        self.opacity[compact] = amount
                except (TypeError, ValueError, OverflowError):
                    pass
            self.compact = self.settings.value('mode') == 'compact'
        self.full_only = []
        self.setWindowTitle('Ship status')
        self.resize(950, 620)
        layout = QVBoxLayout(self)
        scroll = self.scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)
        content = QWidget()
        scroll.setWidget(content)
        body = QVBoxLayout(content)
        body.setSpacing(12)
        self.ship = label()
        self.ship.setProperty('ink','accent');self.ship.setStyleSheet('font-size: 21px; font-weight: bold;')
        body.addWidget(self.ship)
        self.note = label(f'Player reports expire after {TTL} seconds. Verify conditions in game.')
        body.addWidget(self.note)
        self.alert_title = label('', True)
        self.alerts = label()
        body.addWidget(self.alert_title)
        body.addWidget(self.alerts)
        advice_title = label('Flight advice · Say “Report flight advice”', True)
        self.advice = label()
        body.addWidget(advice_title)
        body.addWidget(self.advice)
        self.full_only.extend([advice_title, self.advice])
        grid = self.grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        body.addLayout(grid)
        for col, text in enumerate(('System', 'Current report', 'Age', 'Review history', 'First → last')):
            heading = label(text, True)
            grid.addWidget(heading, 0, col)
            if col >= 3:
                self.full_only.append(heading)
        grid.setColumnStretch(1, 3)
        grid.setColumnStretch(3, 4)
        grid.setColumnStretch(4, 2)
        self.rows = {}
        for row, field in enumerate(FIELDS, 1):
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setMinimumWidth(130)
            bar.setAccessibleName(LABELS[field])
            age, trace, delta = label(), Trace(), label()
            self.rows[field] = bar, age, trace, delta
            self.full_only.extend((trace, delta))
            for col, widget in enumerate((label(LABELS[field]), bar, age, trace, delta)):
                grid.addWidget(widget, row, col)
        self.caption = label()
        body.addWidget(self.caption)
        self.full_only.append(self.caption)
        self.performance = label()
        body.addWidget(self.performance)
        self.full_only.append(self.performance)
        self.atmosphere = label()
        body.addWidget(self.atmosphere)
        self.rates = label()
        body.addWidget(self.rates)
        title = label('Preflight · Say “Run preflight”', True)
        self.mission = PageComboBox()
        self.mission.addItem('Follow warning preset (custom uses everyday flight)', '')
        for name in ship_preflight.MISSIONS:
            self.mission.addItem(name, name)
        self.mission.setToolTip('Select preparation advice without changing your ship warning limits.')
        self.mission.setAccessibleName('Preflight mission')
        self.mission_history = owner.hud_history
        self.lifecycle_status = label()
        lifecycle_panel = QWidget()
        lifecycle_layout = QVBoxLayout(lifecycle_panel)
        lifecycle_layout.setContentsMargins(0, 0, 0, 0)
        lifecycle_layout.addWidget(label('Mission lifecycle · player-reported', True))
        lifecycle_layout.addWidget(self.lifecycle_status)
        self.lifecycle_result = label()
        lifecycle_layout.addWidget(self.lifecycle_result)
        self.lifecycle_buttons = {}
        for action, button_title in (('prepare','Prepare mission'),('depart','Report departure'),
                              ('arrive','Report arrival'),('trips','Direct trips'),('complete','Close mission record'),
                              ('abandon','Abandon record'),('history','Mission history'),
                              ('analytics','Mission analytics'),('finances','Enter mission totals'),
                              ('ship-profitability','Compare ships'),('profession-profitability','Compare professions'),
                              ('selected-profitability','Selected ship professions'),
                              ('preferences','Mission preferences'),('recommendation','Recommend mission'),
                              ('loadout','Installed loadout'),('offers','Compare contracts'),
                              ('shopping-route','Shopping route')):
            button = QPushButton(button_title)
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, name=action: self.lifecycle_action(name))
            self.lifecycle_buttons[action] = button
            lifecycle_layout.addWidget(button)
        body.addWidget(lifecycle_panel)
        self.full_only.append(lifecycle_panel)
        self.preflight = label()
        for widget in (title, self.mission, self.preflight):
            body.addWidget(widget)
            self.full_only.append(widget)
        checklist_panel = QWidget()
        checklist_layout = QVBoxLayout(checklist_panel)
        checklist_layout.setContentsMargins(0, 0, 0, 0)
        checklist_layout.addWidget(label('Preparation checklist · player confirmations only', True))
        checklist_layout.addWidget(label('Session only. Switching ships clears confirmations. Say “Confirm preflight equipment” or “Report preflight checklist”.'))
        self.checklist_summary = label()
        checklist_layout.addWidget(self.checklist_summary)
        self.checklist_boxes = {}
        for item in dict.fromkeys(ship_preflight.COMMON_ITEMS + tuple(
                item for group in ship_preflight.MISSION_ITEMS.values() for item in group)):
            box = QCheckBox(item.capitalize())
            box.setToolTip('Confirm only after checking in game. This does not change HUD readings.')
            box.toggled.connect(lambda checked, name=item: self.set_checklist_item(name, checked))
            self.checklist_boxes[item] = box
            checklist_layout.addWidget(box)
        reset = QPushButton('Reset current mission checklist')
        reset.setAutoDefault(False)
        reset.clicked.connect(self.reset_checklist)
        checklist_layout.addWidget(reset)
        body.addWidget(checklist_panel)
        self.full_only.append(checklist_panel)
        post_panel = QWidget()
        post_layout = QVBoxLayout(post_panel)
        post_layout.setContentsMargins(0, 0, 0, 0)
        post_layout.addWidget(label('Postflight · turnaround checklist', True))
        post_layout.addWidget(label('Confirm only after reviewing the task in game, including whether it is needed. These checks do not alter HUD readings or preflight confirmations. Say “Report postflight checklist”.'))
        self.postflight_summary = label()
        post_layout.addWidget(self.postflight_summary)
        self.postflight_boxes = {}
        for item in dict.fromkeys(ship_postflight.COMMON_ITEMS + tuple(
                item for group in ship_postflight.MISSION_ITEMS.values() for item in group)):
            box = QCheckBox(item.capitalize())
            box.setToolTip('Player review only; verify in game before marking complete.')
            box.toggled.connect(lambda checked, name=item: self.set_postflight_item(name, checked))
            self.postflight_boxes[item] = box
            post_layout.addWidget(box)
        reset_post = QPushButton('Reset postflight checklist')
        reset_post.setAutoDefault(False)
        reset_post.clicked.connect(self.reset_postflight)
        post_layout.addWidget(reset_post)
        body.addWidget(post_panel)
        self.full_only.append(post_panel)
        self.mission.currentIndexChanged.connect(self.refresh)
        body.addStretch()
        options = QHBoxLayout()
        layout.addLayout(options)
        position = self.position_button = QPushButton('Position')
        position.setAutoDefault(False)
        menu = QMenu(position)
        for name in ('Top left', 'Top right', 'Bottom left', 'Bottom right', 'Center'):
            menu.addAction(name).triggered.connect(lambda checked=False, corner=name: self.place(corner))
        menu.addSeparator()
        menu.addAction('Reset this view').triggered.connect(self.reset_view)
        self.warning_action = menu.addAction('Warnings…')
        self.warning_action.triggered.connect(self.edit_thresholds)
        position.setMenu(menu)
        options.addWidget(position)
        thresholds = QPushButton('Warnings')
        thresholds.setToolTip('Set shared or ship-specific warning thresholds')
        thresholds.setAutoDefault(False)
        thresholds.clicked.connect(self.edit_thresholds)
        options.addWidget(thresholds)
        self.full_only.append(thresholds)
        options.addStretch()
        options.addWidget(QLabel('Opacity'))
        self.opacity_input = PageIntegerSpinBox()
        self.opacity_input.setRange(40, 100)
        self.opacity_input.setSuffix('%')
        self.opacity_input.setSingleStep(5)
        self.opacity_input.setAccessibleName('Dashboard opacity')
        self.opacity_input.valueChanged.connect(self.set_opacity)
        options.addWidget(self.opacity_input)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.toggle = QPushButton('Compact · always on top')
        self.toggle.setAutoDefault(False)
        self.toggle.clicked.connect(self.toggle_compact)
        actions.addWidget(self.toggle)
        for text, action in [('Select ship', owner.choose_history_ship),
                             ('Enter reading', owner.enter_manual_reading),
                             ('Review history', lambda: show_history(self, owner.hud_history)),
                             ('Close', self.close)]:
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(action)
            actions.addWidget(button)
            if text != 'Close':
                self.full_only.append(button)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)

        self.apply_view()

    def edit_thresholds(self):
        store = self.owner.manual_awareness
        dialog = QDialog(self)
        dialog.setWindowTitle('HUD warning thresholds')
        ship = self.owner.hud_history.ship
        dialog.resize(460, 350)
        form = QFormLayout(dialog)
        scope = f'Saving for {ship} only.' if ship else 'Saving shared limits for ships without overrides.'
        form.addRow(label(scope + ' Warn at or below these percentages. Forecasts use the same limits. '
                          f'Critical fuel warnings stay at {CRITICAL}%.'))
        selector = PageComboBox()
        selector.setObjectName('warningPreset')
        if ship:
            selector.addItem(presets.SHARED)
        selector.addItems(list(presets.PRESETS))
        selector.addItem('Custom')
        inherited = ship and presets.selected(self.settings, ship) is None
        selector.setCurrentText(presets.SHARED if inherited else presets.preset_name(store.limits))
        form.addRow('Preset', selector)
        fields = {}
        for key in FIELDS:
            spin = PageIntegerSpinBox()
            spin.setObjectName(key)
            spin.setRange(MIN_LIMITS[key], 100)
            spin.setValue(store.limits[key])
            spin.setSuffix('%')
            fields[key] = spin
            form.addRow(LABELS[key], spin)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        reset = buttons.addButton('Restore defaults', QDialogButtonBox.ButtonRole.ResetRole)

        def populate(name):
            if name == presets.SHARED:
                values = load_limits(self.settings) if self.settings is not None else store.limits
            elif name in presets.PRESETS:
                values = presets.PRESETS[name]
            else:
                return
            for key, spin in fields.items():
                spin.blockSignals(True)
                spin.setValue(values[key])
                spin.blockSignals(False)

        selector.currentTextChanged.connect(populate)
        for spin in fields.values():
            spin.valueChanged.connect(lambda _: selector.setCurrentText('Custom'))
        reset.clicked.connect(lambda: selector.setCurrentText('Everyday flight'))
        form.addRow(buttons)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            limits = {key: spin.value() for key, spin in fields.items()}
            if self.settings is not None:
                limits = presets.save(self.settings, ship, limits, selector.currentText() == presets.SHARED)
                if self.settings.status() != QSettings.Status.NoError:
                    QMessageBox.warning(self, 'HUD warnings', 'Limits applied for this session. Could not save them to disk.')
            store.set_limits(limits)
            self.refresh()
        finally:
            dialog.deleteLater()

    def set_opacity(self, value):
        self.opacity[self.compact] = value
        self.setWindowOpacity(value/100)

    def remember(self):
        if not self.isMinimized():
            self.saved_geometry[self.compact] = self.saveGeometry()
        if self.settings is None:
            return
        key = 'compact' if self.compact else 'full'
        self.settings.setValue('mode', key)
        self.settings.setValue(key+'/opacity', self.opacity[self.compact])
        if self.compact in self.saved_geometry:
            self.settings.setValue(key+'/geometry', self.saved_geometry[self.compact])
        self.settings.sync()

    def place(self, corner):
        screen = self.screen() or QGuiApplication.primaryScreen()
        if not screen:
            return
        if self.isMaximized():
            self.showNormal()
        area = screen.availableGeometry().adjusted(10,10,-10,-10)
        frame = self.frameGeometry()
        dx = max(0, area.width()-frame.width())
        dy = max(0, area.height()-frame.height())
        x = dx//2 if corner == 'Center' else dx if corner.endswith('right') else 0
        y = dy//2 if corner == 'Center' else dy if corner.startswith('Bottom') else 0
        self.move(area.x()+x, area.y()+y)

    def ensure_reachable(self):
        if self.isMinimized() or self.isMaximized():
            return
        frame = self.frameGeometry()
        title = frame.adjusted(0, 0, 0, 24-frame.height())
        for screen in QGuiApplication.screens():
            overlap = title.intersected(screen.availableGeometry())
            if overlap.width() >= 80 and overlap.height() >= 12:
                return
        self.place('Center')

    def reset_view(self):
        self.showNormal()
        self.opacity_input.setValue(100)
        self.resize(*((390, 430) if self.compact else (950, 620)))
        self.place('Center')

    def toggle_compact(self):
        self.remember()
        self.switching = True
        try:
            self.compact = not self.compact
            self.apply_view()
            self.showNormal()
        finally:
            self.switching = False
        self.remember()
        self.refresh()

    def apply_view(self):
        position = self.pos()
        self.position_button.setText('Options' if self.compact else 'Position')
        self.warning_action.setVisible(self.compact)
        self.toggle.setText('Full dashboard' if self.compact else 'Compact · always on top')
        self.setWindowTitle('Ship status · Pinned' if self.compact else 'Ship status')
        for widget in self.full_only:
            widget.setVisible(not self.compact)
        self.grid.setColumnStretch(3, 0 if self.compact else 4)
        self.grid.setColumnStretch(4, 0 if self.compact else 2)
        self.grid.setHorizontalSpacing(8 if self.compact else 16)
        self.grid.setVerticalSpacing(6 if self.compact else 10)
        self.note.setText(f'Confirmed reports · expire after {TTL}s' if self.compact else
                          f'Player reports expire after {TTL} seconds. Verify conditions in game.')
        self.layout().activate()
        # Applying native flags can hide the window during a view change.
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.compact)
        self.opacity_input.setValue(self.opacity[self.compact])
        self.setWindowOpacity(self.opacity[self.compact]/100)
        geometry = self.saved_geometry.get(self.compact)
        if geometry is None or not self.restoreGeometry(geometry):
            self.resize(*((390, 430) if self.compact else (950, 620)))
            if self.switching:
                self.move(position)
        self.scroll.verticalScrollBar().setValue(0)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        if not self.switching:
            self.remember()
        super().hideEvent(event)

    def preflight_mission(self):
        if self.mission_history is not self.owner.hud_history:
            self.mission_history = self.owner.hud_history
            self.mission.blockSignals(True)
            self.mission.setCurrentIndex(0)
            self.mission.blockSignals(False)
        return mission_lifecycle.active_kind(self.owner, self.mission.currentData() or '')

    def edit_mission_totals(self):
        from PySide6.QtWidgets import QLineEdit
        from .mission_analytics import OUTCOMES, update_finances
        ledger=mission_lifecycle.ledger_for(self.owner)
        mission=ledger.active
        if mission is None:
            return
        dialog=QDialog(self)
        dialog.setWindowTitle('Mission totals · manual aUEC')
        form=QFormLayout(dialog)
        form.addRow(label('Enter total revenue and expenses, not increments. Blank means unknown; 0 means confirmed zero. Outcome is your own report.'))
        revenue=QLineEdit('' if mission.revenue is None else str(mission.revenue))
        expenses=QLineEdit('' if mission.expenses is None else str(mission.expenses))
        revenue.setMaxLength(13)
        expenses.setMaxLength(13)
        outcome=PageComboBox()
        outcome.addItems(list(OUTCOMES))
        outcome.setCurrentText(mission.result)
        form.addRow('Revenue (aUEC)',revenue)
        form.addRow('Expenses (aUEC)',expenses)
        form.addRow('Outcome',outcome)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        form.addRow(buttons)
        buttons.rejected.connect(dialog.reject)
        def save():
            if ledger.active is not mission:
                dialog.reject()
                return
            try:
                update_finances(mission,revenue.text(),expenses.text(),outcome.currentText())
            except ValueError as exc:
                QMessageBox.warning(dialog,'Check mission totals',str(exc))
                return
            dialog.accept()
        buttons.accepted.connect(save)
        try:
            if dialog.exec()==QDialog.DialogCode.Accepted:
                self.lifecycle_result.setText(mission_lifecycle.command_response(self.owner,('mission-finances',''),monotonic()))
        finally:
            dialog.deleteLater()
        self.refresh()

    def edit_mission_preferences(self):
        from .mission_recommendations import GOALS, Preferences, store_for
        if mission_lifecycle.private_mode(self.owner):
            QMessageBox.information(self,'Mission preferences','Unavailable in private mode.')
            return
        ship=self.owner.hud_history.ship
        if not ship:
            QMessageBox.information(self,'Mission preferences','Select a named HUD ship first.')
            return
        from .mission_specs import lookup
        stock = lookup(getattr(self.owner, 'kb', None), ship)
        store=store_for(mission_lifecycle.ledger_for(self.owner))
        try:
            profile=store.load(ship, default=Preferences(stock.suggestions))
        except (OSError,ValueError) as exc:
            QMessageBox.warning(self,'Mission preferences',str(exc))
            return
        dialog=QDialog(self)
        dialog.setWindowTitle('Mission preferences · '+ship)
        form=QFormLayout(dialog)
        form.addRow(label(stock.summary))
        form.addRow(label('New profiles start with stock suggestions. Check each profession against your current equipment before saving. Saved choices take priority.'))
        supported={}
        preferred={}
        for kind in ship_preflight.MISSIONS:
            row=QWidget()
            layout=QHBoxLayout(row)
            layout.setContentsMargins(0,0,0,0)
            yes=QCheckBox('Supported')
            favorite=QCheckBox('Preferred')
            yes.setChecked(kind in profile.supported)
            favorite.setChecked(kind in profile.preferred)
            favorite.setEnabled(yes.isChecked())
            def change(checked, box=favorite):
                if not checked:
                    box.setChecked(False)
                box.setEnabled(checked)
            yes.toggled.connect(change)
            layout.addWidget(yes)
            layout.addWidget(favorite)
            form.addRow(kind,row)
            supported[kind]=yes
            preferred[kind]=favorite
        goal=PageComboBox()
        goal.addItems(list(GOALS))
        goal.setCurrentText(profile.goal)
        form.addRow('Goal',goal)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        form.addRow(buttons)
        buttons.rejected.connect(dialog.reject)
        def save():
            if self.owner.hud_history.ship!=ship or mission_lifecycle.private_mode(self.owner):
                dialog.reject()
                return
            try:
                store.save(ship,Preferences(tuple(k for k,v in supported.items() if v.isChecked()),
                                            tuple(k for k,v in preferred.items() if v.isChecked()),
                                            goal.currentText()))
            except (OSError,ValueError) as exc:
                QMessageBox.warning(dialog,'Mission preferences',str(exc))
                return
            dialog.accept()
        buttons.accepted.connect(save)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
        self.refresh()

    def lifecycle_action(self, action):
        if action=='trips':
            from .trip_learning import open_trips
            open_trips(self)
            self.refresh()
            return
        if action=='loadout':
            from .installed_loadout import open_loadout
            open_loadout(self, self.owner)
            return
        if action=='shopping-route':
            from .shopping_route import open_route
            open_route(self)
            return
        if action=='offers':
            from .mission_offers import open_comparison
            open_comparison(self)
            return
        if action=='preferences':
            self.edit_mission_preferences()
            return
        if action=='finances':
            self.edit_mission_totals()
            return
        result = mission_lifecycle.command_response(self.owner,('mission-'+action,''),monotonic(),self.preflight_mission())
        if action in ('ship-profitability','profession-profitability','selected-profitability','recommendation'):
            from PySide6.QtWidgets import QPlainTextEdit
            dialog=QDialog(self)
            dialog.setWindowTitle('Mission recommendations' if action=='recommendation' else 'Mission profitability · retained records')
            dialog.resize(800,460)
            layout=QVBoxLayout(dialog)
            output=QPlainTextEdit(result)
            output.setReadOnly(True)
            layout.addWidget(output)
            close=QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            close.rejected.connect(dialog.reject)
            layout.addWidget(close)
            try:
                dialog.exec()
            finally:
                dialog.deleteLater()
        elif action in ('history','analytics'):
            dialog=QMessageBox(self)
            dialog.setWindowTitle('Local mission history · latest five' if action=='history' else 'Mission analytics · selected ship')
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            dialog.setText(result)
            dialog.exec()
        else:
            self.lifecycle_result.setText(result)
        self.refresh()

    def refresh_lifecycle(self):
        ledger=mission_lifecycle.ledger_for(self.owner)
        active=ledger.active
        self.lifecycle_status.setText(ledger.status())
        self.mission.setEnabled(active is None)
        if active:
            self.mission.blockSignals(True)
            self.mission.setCurrentText(active.kind)
            self.mission.blockSignals(False)
        phase=active.phase if active else ''
        for action, button in self.lifecycle_buttons.items():
            button.setEnabled(action in ('history','analytics','ship-profitability','profession-profitability','selected-profitability','recommendation','preferences','offers','loadout','shopping-route','trips') or
                              (action=='finances' and bool(active)) or
                              (action=='prepare' and not active) or
                              (action=='depart' and phase=='Preparation') or
                              (action=='arrive' and phase=='Active') or
                              (action=='complete' and phase=='Postflight') or
                              (action=='abandon' and bool(active)))

    def checklist_mission(self):
        return ship_preflight.selected_mission(self.owner.manual_awareness, self.preflight_mission())

    def set_checklist_item(self, item, checked):
        ship_preflight.checklists_for(self.owner).change(self.checklist_mission(), item, checked)
        self.refresh()

    def reset_checklist(self):
        ship_preflight.checklists_for(self.owner).reset(self.checklist_mission())
        self.refresh()

    def refresh_checklist(self):
        mission = self.checklist_mission()
        state = ship_preflight.checklists_for(self.owner)
        self.checklist_summary.setText(state.summary(mission))
        for item, box in self.checklist_boxes.items():
            box.blockSignals(True)
            box.setChecked(item in state.confirmed[mission])
            box.setVisible(item in ship_preflight.checklist_items(mission))
            box.blockSignals(False)

    def set_postflight_item(self, item, checked):
        ship_postflight.checklists_for(self.owner).change(self.checklist_mission(), item, checked)
        self.refresh()

    def reset_postflight(self):
        ship_postflight.checklists_for(self.owner).reset(self.checklist_mission())
        self.refresh()

    def refresh_postflight(self, now):
        mission = self.checklist_mission()
        state = ship_postflight.checklists_for(self.owner)
        self.postflight_summary.setText(ship_postflight.review(self.owner, mission, now))
        for item, box in self.postflight_boxes.items():
            box.blockSignals(True)
            box.setChecked(item in state.confirmed[mission])
            box.setVisible(item in ship_postflight.checklist_items(mission))
            box.blockSignals(False)

    def refresh(self):
        self.ensure_reachable()
        now = monotonic()
        store = self.owner.manual_awareness
        history = self.owner.hud_history
        self.ship.setText(history.ship or 'Session only')
        fresh = store.fresh(now)
        warnings = store.warnings(now)
        self.alert_title.setText(f'Warnings · {len(warnings)} · {presets.preset_name(store.limits)}')
        self.alert_title.setStyleSheet('font-weight: bold; color: '+(COLORS['caution' if warnings else 'accent']))
        details = ('\n'.join(store.message(row, now) for row in warnings)
                            or 'No warnings from current reports. Missing readings cannot establish safety.')
        if self.compact:
            brief = []
            for _, key, level, _ in warnings:
                if level == 'forecast':
                    brief.append(f'{LABELS[key]} falling toward low')
                elif level == 'nonbreathable':
                    brief.append('Atmosphere non-breathable')
                else:
                    brief.append(f'{LABELS[key]} {level}')
            self.alerts.setToolTip(details)
            self.alerts.setText('  •  '.join(brief) or 'No warnings from current reports.')
        else:
            self.alerts.setToolTip('')
            self.alerts.setText(details)
            self.advice.setText(recommend(store, history, now))
            self.refresh_lifecycle()
            self.preflight.setText(ship_preflight.review(store, now, self.preflight_mission()))
            self.refresh_checklist()
            self.refresh_postflight(now)
        rates = []
        for index, field in enumerate(FIELDS):
            bar, age, trace, delta = self.rows[field]
            bar.setToolTip(f'Low warning at {store.limits[field]}% or below')
            if field in fresh:
                value, elapsed = fresh[field]
                bar.setValue(round(value))
                bar.setFormat(f'{value:g}%')
                age.setText(f'{int(elapsed)} s')
            else:
                bar.setValue(0)
                bar.setFormat('Expired' if field in store.values else 'Unknown')
                age.setText('—')
            if self.compact:
                continue
            estimate = store.estimate(field, now)
            if estimate and not estimate.approaching:
                rates.append(estimate.describe(LABELS[field]))
            series = tuple(values[index] for _, values in history.entries)
            trace.set_values(series)
            known = [x for x in series if x is not None]
            change = '—' if not known else f'{known[0]}%'
            if len(known)>1:
                change += f' → {known[-1]}% ({known[-1]-known[0]:+d} pp)'
            delta.setText(change)
        if not self.compact:
            self.performance.setText(history.performance())
        self.caption.setText(f'{len(history.entries)} confirmed screenshot reviews · 0–100% by review order · '
                             'Gaps mean no reading. Changes are in percentage points (pp).')
        atmosphere = fresh.get('environment_breathable')
        self.atmosphere.setText('Atmosphere · '+('Unknown or expired' if atmosphere is None else
            ('Breathable' if atmosphere[0] else 'Non-breathable')+f' · {int(atmosphere[1])} s ago'))
        self.rates.setText('\n'.join(rates))
        self.rates.setVisible(bool(rates))
