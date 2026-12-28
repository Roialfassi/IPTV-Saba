import logging
import sys
from src.view import ruby
from PyQt5.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QApplication,
    QFrame, QGraphicsDropShadowEffect, QMessageBox, QDialog, QLineEdit,
    QMenu
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QPainter, QColor, QIcon

from src.controller.controller import Controller
from src.utils.resource_path import resource_path

# Logging is configured centrally in iptv_app.py; just get a module logger.
logger = logging.getLogger(__name__)

# Constants
WINDOW_ICON_PATH = resource_path("Assets/iptv-logo2.ico")


class CreateProfileDialog(QDialog):
    """
    Dialog to create or edit a profile by entering a name and URL.

    Pass ``name``/``url`` to pre-fill the fields (used when editing), and
    ``title``/``submit_text`` to relabel the dialog for the edit case.
    """

    def __init__(self, parent=None, name: str = "", url: str = "",
                 title: str = "Create New Profile", submit_text: str = "Create"):
        super().__init__(parent)
        self._initial_name = name
        self._initial_url = url
        self._title = title
        self._submit_text = submit_text
        self.setWindowTitle(title)
        self.setWindowIcon(QIcon(WINDOW_ICON_PATH))
        self.setMinimumSize(460, 300)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.init_ui()

    def init_ui(self):
        self.setStyleSheet(ruby.STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        title = QLabel(self._title)
        title.setStyleSheet("font-size:23px;font-weight:600")
        layout.addWidget(title)
        self.name_input = QLineEdit(self._initial_name)
        self.name_input.setPlaceholderText("Enter Profile Name")
        self.url_input = QLineEdit(self._initial_url)
        self.url_input.setPlaceholderText("Enter Profile URL")
        for text, field in (("Profile name", self.name_input), ("Playlist URL", self.url_input)):
            label = QLabel(text)
            label.setBuddy(field)
            layout.addWidget(label)
            layout.addWidget(field)
        actions = QHBoxLayout()
        actions.addStretch()
        self.cancel_button = ruby.button("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        self.create_button = ruby.button(self._submit_text, tone="primary")
        self.create_button.clicked.connect(self.accept)
        self.create_button.setDefault(True)
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.create_button)
        layout.addLayout(actions)

    def get_inputs(self):
        """
        Retrieves the entered profile name and URL.

        Returns:
            tuple: (profile_name, profile_url)
        """
        return self.name_input.text().strip(), self.url_input.text().strip()

    def accept(self):
        """
        Overrides the accept method to validate inputs before closing the dialog.

        Validates that both profile name and URL are provided, showing
        specific error messages for each missing field.
        """
        name, url = self.get_inputs()
        if not name and not url:
            QMessageBox.warning(self, "Incomplete Data", "Please enter both a profile name and URL.")
            return
        if not name:
            QMessageBox.warning(self, "Missing Profile Name", "Please enter a name for the profile.")
            return
        if not url:
            QMessageBox.warning(self, "Missing Profile URL", "Please enter the M3U playlist URL for the profile.")
            return
        # Additional validation can be added here (e.g., URL format)
        super().accept()


class LoginScreen(QWidget):
    # Define a new signal to indicate successful login with profile URL
    login_success = pyqtSignal(str)  # Emitting the profile's URL
    easy_mode_success = pyqtSignal(str)  # Emitting the profile's URL

    def __init__(self, controller: Controller):
        super().__init__()
        self.controller = controller
        self.init_ui()
        self.load_profiles()
        self.connect_signals()

    def init_ui(self):
        self.setWindowTitle("IPTV Saba · Profile Selection")
        self.setWindowIcon(QIcon(WINDOW_ICON_PATH))
        self.setStyleSheet(ruby.STYLE)
        self.resize(1080, 720)
        self._background = None
        self.auto_login = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 18, 24, 18)
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(500)
        card.setMaximumHeight(568)
        outer.addWidget(card, 0, Qt.AlignHCenter)
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(70)
        shadow.setOffset(0, 18)
        shadow.setColor(QColor(0, 0, 0, 135))
        card.setGraphicsEffect(shadow)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(34, 30, 34, 32)
        layout.setSpacing(20)
        layout.addWidget(ruby.brand(38))
        title = QLabel("Select Your Profile")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        self.profiles_list = ruby.RubyList("profile")
        self.profiles_list.setToolTip("Double-click to log in. Right-click to edit or delete.")
        layout.addWidget(self.profiles_list, 1)
        self.empty_label = QLabel("Create a profile to get started.")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setObjectName("muted")
        layout.addWidget(self.empty_label, 1)
        self.auto_login_checkbox = ruby.RememberBox("Remember this profile")
        self.auto_login_checkbox.stateChanged.connect(self.update_auto_login)
        layout.addWidget(self.auto_login_checkbox)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.login_button = ruby.button("Login", "play", "primary")
        self.easy_mode_button = ruby.button("Easy Mode", "easy", "rose")
        self.create_profile_button = ruby.button("Create Profile", "plus")
        for btn, weight in ((self.login_button, 10), (self.easy_mode_button, 11),
                            (self.create_profile_button, 13)):
            btn.setMinimumHeight(46)
            actions.addWidget(btn, weight)
        layout.addLayout(actions)

    def paintEvent(self, event):
        key = (self.size(), self.devicePixelRatioF())
        if self._background is None or self._background[0] != key:
            self._background = key, ruby.backdrop(*key)
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._background[1])
        painter.end()

    def connect_signals(self):
        # Connect buttons to their respective slots
        self.login_button.clicked.connect(self.handle_login)
        self.easy_mode_button.clicked.connect(self.handle_easy_mode)
        self.create_profile_button.clicked.connect(self.open_create_profile_dialog)

        # Profile list interactions: double-click to log in, right-click to
        # edit/delete.
        self.profiles_list.itemDoubleClicked.connect(self.handle_login)
        self.profiles_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.profiles_list.customContextMenuRequested.connect(self._show_profile_context_menu)

        # Connect Controller signals to GUI slots
        self.controller.profiles_updated.connect(self.load_profiles)
        self.controller.error_occurred.connect(self.show_error)

    def load_profiles(self):
        """
        Loads profiles from the Controller and populates the profiles list.
        """
        current = self.profiles_list.currentItem()
        previous = current.text() if current else None
        self.profiles_list.clear()
        profiles = self.controller.list_profiles()
        self.profiles_list.addItems(profiles)
        self.empty_label.setVisible(not profiles)
        self.profiles_list.setVisible(bool(profiles))
        self.login_button.setEnabled(bool(profiles))
        self.easy_mode_button.setEnabled(bool(profiles))
        if profiles:
            self.profiles_list.setCurrentRow(profiles.index(previous) if previous in profiles else 0)
            self.login_button.setFocus()
        else:
            self.create_profile_button.setFocus()

    def handle_login(self):
        """
        Handles the login process by selecting the active profile and emitting the login_success signal.
        """
        selected_items = self.profiles_list.selectedItems()
        if not selected_items:
            QMessageBox.warning(self, "No Profile Selected", "Please select a profile to login.")
            return
        profile_name = selected_items[0].text()
        profile = self.controller.profile_manager.get_profile(profile_name)
        if not profile:
            QMessageBox.critical(self, "Error", "Selected profile does not exist.")
            return
        # Select the profile in the Controller
        self.controller.select_profile(profile_name)
        if self.auto_login:
            self.controller.config_manager.set_value("auto_login_enabled", True)
        else:
            self.controller.config_manager.set_value("auto_login_enabled", False)
        self.controller.config_manager.set_value("last_active_profile_id", profile_name)
        # Emit the login_success signal with the profile's URL
        self.login_success.emit(profile.url)

    def handle_easy_mode(self):
        """
        Handles the login process by selecting the active profile and emitting the login_success signal.
        """
        try:
            selected_items = self.profiles_list.selectedItems()
            if not selected_items:
                QMessageBox.warning(self, "No Profile Selected", "Please select a profile to login.")
                return
            profile_name = selected_items[0].text()
            profile = self.controller.profile_manager.get_profile(profile_name)
            if not profile:
                QMessageBox.critical(self, "Error", "Selected profile does not exist.")
                return
            if len(profile.favorites) < 1:
                QMessageBox.critical(self, "Error", "Need to add favorites to this profile.")
                return
            self.controller.select_profile(profile_name)
            self.easy_mode_success.emit(profile.url)
        except Exception as e:
            logger.error(f"Error in handle_easy_mode: {e}")

    def open_create_profile_dialog(self):
        """
        Opens a dialog to create a new profile.
        """
        dialog = CreateProfileDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            name, url = dialog.get_inputs()
            if not name:
                QMessageBox.warning(self, "Missing Profile Name", "Please enter a name for the profile.")
                return
            if not url:
                QMessageBox.warning(self, "Missing Profile URL", "Please enter the M3U playlist URL for the profile.")
                return
            try:
                self.controller.create_profile(name, url)
            except Exception as e:
                logger.error(f"Error creating profile: {e}")

    def _show_profile_context_menu(self, pos):
        """
        Show an Edit/Delete context menu for the profile under the cursor.

        Args:
            pos: Position of the right-click, in list-widget coordinates.
        """
        item = self.profiles_list.itemAt(pos)
        if not item:
            return
        name = item.text()
        menu = QMenu(self)
        edit_action = menu.addAction(ruby.icon("edit"), "Edit Profile")
        delete_action = menu.addAction(ruby.icon("remove", "#ff7f94"), "Delete Profile")
        chosen = menu.exec_(self.profiles_list.viewport().mapToGlobal(pos))
        if chosen == edit_action:
            self._edit_profile(name)
        elif chosen == delete_action:
            self._delete_profile(name)

    def _edit_profile(self, name: str):
        """
        Open a pre-filled dialog to edit the named profile's name/URL.

        Args:
            name (str): The current name of the profile to edit.
        """
        profile = self.controller.profile_manager.get_profile(name)
        if not profile:
            QMessageBox.critical(self, "Error", "Selected profile does not exist.")
            return
        dialog = CreateProfileDialog(self, name=profile.name, url=profile.url,
                                     title="Edit Profile", submit_text="Save")
        if dialog.exec_() == QDialog.Accepted:
            new_name, new_url = dialog.get_inputs()
            if not new_name:
                QMessageBox.warning(self, "Missing Profile Name", "Please enter a name for the profile.")
                return
            if not new_url:
                QMessageBox.warning(self, "Missing Profile URL", "Please enter the M3U playlist URL for the profile.")
                return
            self.controller.edit_profile(name, new_name, new_url)

    def _delete_profile(self, name: str):
        """
        Confirm and delete the named profile.

        Args:
            name (str): The name of the profile to delete.
        """
        reply = QMessageBox.question(
            self, "Delete Profile",
            f"Delete profile '{name}'?\n\nThis also removes its favorites and history. "
            "This action cannot be undone.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.controller.delete_profile(name)

    def show_error(self, message: str):
        """
        Displays an error message to the user.

        Args:
            message (str): The error message to display.
        """
        QMessageBox.critical(self, "Error", message)

    def update_auto_login(self, state: int) -> None:
        """
        Update the auto-login preference based on checkbox state.

        Args:
            state: The checkbox state value (Qt.Checked or Qt.Unchecked).
        """
        self.auto_login = state == Qt.Checked

    def closeEvent(self, event):
        """
        Handle window close event for clean exit.
        
        Ensures any open dialogs are closed and resources are cleaned up.
        """
        # Close any open dialogs
        for child in self.findChildren(QDialog):
            try:
                child.close()
            except Exception:
                pass
        
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(WINDOW_ICON_PATH))
    controller = Controller()
    login_screen = LoginScreen(controller)
    logger.info("Starting login screen")
    login_screen.show()
    logger.info("Login screen started")
    sys.exit(app.exec_())
