"""
Recording Scheduler - QTimer-based scheduler for automatic recordings.

Monitors scheduled recordings and triggers start/stop at appropriate times.
Integrates with DownloadRecordManager for actual recording operations.

Schedule lifecycle (persisted RecordingStatus):

    PENDING --start time reached, window still open--> RECORDING
    PENDING --window passed while the app was not running--> FAILED ("missed")
    PENDING --user cancels--> CANCELLED
    RECORDING --recording_stopped (end time / user stop)--> COMPLETED
    RECORDING --recording_error--> FAILED
    RECORDING --user cancels / scheduler stops--> CANCELLED
    RECORDING --not owned by this session (app closed mid-recording)--> FAILED

The scheduler owns a RECORDING schedule while its id is in
``_active_recordings``; the entry is only removed when the download manager
reports the final outcome (or on cancel), so the completion signal - which
arrives asynchronously after the file is finalized - can always be matched.
"""
import logging
from typing import Dict, Optional, Set

from PyQt5.QtCore import QObject, pyqtSignal, QTimer

from src.model.scheduled_recording import ScheduledRecording, RecordingStatus
from src.services.schedule_manager import ScheduleManager
from src.services.download_record_manager import DownloadRecordManager

logger = logging.getLogger(__name__)


class RecordingScheduler(QObject):
    """
    QTimer-based scheduler for automatic recordings.

    Monitors pending schedules and triggers recordings at the scheduled times.
    Uses QTimer for precise timing within the Qt event loop.
    """

    # Signals
    schedule_started = pyqtSignal(str, str)  # schedule_id, channel_name
    schedule_completed = pyqtSignal(str, str, str)  # schedule_id, channel_name, output_path
    schedule_failed = pyqtSignal(str, str, str)  # schedule_id, channel_name, error_message
    schedule_cancelled = pyqtSignal(str, str)  # schedule_id, channel_name

    # Check interval in milliseconds (check every 30 seconds)
    CHECK_INTERVAL_MS = 30000

    MISSED_MESSAGE = "Missed: the app was not running during the scheduled time"
    INTERRUPTED_MESSAGE = "Interrupted: the app was closed while recording"

    def __init__(
        self,
        schedule_manager: ScheduleManager,
        download_manager: DownloadRecordManager,
        parent=None
    ):
        """
        Initialize the recording scheduler.

        Args:
            schedule_manager: Manager for schedule persistence.
            download_manager: Manager for actual recording operations.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._schedule_manager = schedule_manager
        self._download_manager = download_manager

        # Active recording timers (schedule_id -> QTimer for stop)
        self._stop_timers: Dict[str, QTimer] = {}

        # Recordings owned by this session (schedule_id -> recording_id).
        # Kept until the download manager reports the final outcome.
        self._active_recordings: Dict[str, str] = {}

        # Schedules whose stop was requested and whose recording_stopped
        # signal is still pending (avoids issuing a second stop).
        self._stopping: Set[str] = set()

        # Main check timer
        self._check_timer = QTimer(self)
        self._check_timer.timeout.connect(self._check_schedules)

        # Connect download manager signals
        self._download_manager.recording_stopped.connect(self._on_recording_stopped)
        self._download_manager.recording_error.connect(self._on_recording_error)

        logger.info("RecordingScheduler initialized")

    def start(self):
        """Start the scheduler."""
        # Do an immediate check (also recovers missed / interrupted schedules)
        self._check_schedules()
        # Start periodic checking
        self._check_timer.start(self.CHECK_INTERVAL_MS)
        logger.info("RecordingScheduler started")

    def stop(self):
        """Stop the scheduler and all active recordings (logout / app exit)."""
        self._check_timer.stop()

        # Finalize synchronously: during shutdown the event loop may not run
        # the deferred finalization, which would leave VLC unreleased.
        for schedule_id in list(self._active_recordings.keys()):
            self._stop_recording(schedule_id, cancelled=True, blocking=True)

        # Cancel all stop timers
        for timer in self._stop_timers.values():
            timer.stop()
        self._stop_timers.clear()

        logger.info("RecordingScheduler stopped")

    # ========================== Periodic check ==========================

    def _check_schedules(self):
        """Start due schedules, stop finished ones, recover stale states."""
        for schedule in self._schedule_manager.get_pending_schedules():
            if schedule.is_missed:
                self._mark_failed(schedule, self.MISSED_MESSAGE)
            elif schedule.should_start_now:
                self._start_recording(schedule)

        for schedule in self._schedule_manager.get_active_schedules():
            if schedule.id not in self._active_recordings:
                # Persisted as RECORDING but no recording exists in this
                # session: the app was closed or crashed mid-recording.
                self._mark_failed(schedule, self.INTERRUPTED_MESSAGE)
            elif schedule.should_stop_now:
                self._stop_recording(schedule.id)

    def _mark_failed(self, schedule: ScheduledRecording, message: str):
        """Move a schedule to FAILED and announce it."""
        self._schedule_manager.update_status(
            schedule.id, RecordingStatus.FAILED, error_message=message
        )
        self.schedule_failed.emit(schedule.id, schedule.channel_name, message)
        logger.warning(f"Schedule {schedule.id} ({schedule.channel_name}) failed: {message}")

    # ========================== Start / stop ==========================

    def _start_recording(self, schedule: ScheduledRecording):
        """
        Start a scheduled recording.

        Args:
            schedule: The schedule to start recording.
        """
        logger.info(f"Starting scheduled recording: {schedule.channel_name}")

        # Generate recording ID
        recording_id = f"scheduled_{schedule.id}"

        try:
            # Start recording via download manager
            success = self._download_manager.start_recording(
                recording_id,
                schedule.channel_name,
                schedule.stream_url
            )

            if success:
                self._active_recordings[schedule.id] = recording_id
                self._schedule_manager.update_status(schedule.id, RecordingStatus.RECORDING)

                # Set up stop timer
                self._setup_stop_timer(schedule)

                self.schedule_started.emit(schedule.id, schedule.channel_name)
                logger.info(f"Scheduled recording started: {schedule.channel_name}")
            else:
                self._mark_failed(schedule, "Failed to start recording")

        except Exception as e:
            logger.error(f"Error starting scheduled recording: {e}")
            self._mark_failed(schedule, str(e))

    def _setup_stop_timer(self, schedule: ScheduledRecording):
        """
        Set up a timer to stop the recording at the scheduled end time.

        Args:
            schedule: The active schedule.
        """
        # Calculate milliseconds until end
        ms_until_end = max(0, int(schedule.time_until_end * 1000))

        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda sid=schedule.id: self._stop_recording(sid))
        timer.start(ms_until_end)

        self._stop_timers[schedule.id] = timer
        logger.debug(f"Stop timer set for {schedule.id}: {ms_until_end}ms")

    def _cancel_stop_timer(self, schedule_id: str):
        timer = self._stop_timers.pop(schedule_id, None)
        if timer:
            timer.stop()

    def _release(self, schedule_id: str):
        """Forget a schedule this session owned (final outcome known)."""
        self._active_recordings.pop(schedule_id, None)
        self._stopping.discard(schedule_id)
        self._cancel_stop_timer(schedule_id)

    def _stop_recording(self, schedule_id: str, cancelled: bool = False, blocking: bool = False):
        """
        Stop a scheduled recording.

        Normal completion only *requests* the stop: the schedule stays owned
        until recording_stopped arrives and _on_recording_stopped marks it
        COMPLETED. A cancel is final immediately.

        Args:
            schedule_id: ID of the schedule to stop.
            cancelled: True if cancelled by user/shutdown, False if normal completion.
            blocking: Finalize the recording synchronously (shutdown).
        """
        recording_id = self._active_recordings.get(schedule_id)
        if not recording_id:
            return
        schedule = self._schedule_manager.get_schedule(schedule_id)
        channel_name = schedule.channel_name if schedule else schedule_id

        self._cancel_stop_timer(schedule_id)

        if cancelled:
            self._release(schedule_id)
            self._schedule_manager.update_status(schedule_id, RecordingStatus.CANCELLED)
            self.schedule_cancelled.emit(schedule_id, channel_name)
            logger.info(f"Scheduled recording cancelled: {channel_name}")
            # recording_stopped will arrive for an id we no longer own: ignored.
            self._download_manager.stop_recording(recording_id, blocking=blocking)
            return

        if schedule_id in self._stopping:
            return  # stop already requested; waiting for recording_stopped

        logger.info(f"Stopping scheduled recording: {channel_name}")
        self._stopping.add(schedule_id)
        if not self._download_manager.stop_recording(recording_id, blocking=blocking):
            # The manager no longer has it and never reported an outcome.
            self._release(schedule_id)
            if schedule:
                self._mark_failed(schedule, "Recording was no longer active")

    # ========================== Download manager outcomes ==========================

    def _schedule_for_recording(self, recording_id: str) -> Optional[str]:
        for schedule_id, rec_id in self._active_recordings.items():
            if rec_id == recording_id:
                return schedule_id
        return None

    def _on_recording_stopped(self, recording_id: str, output_path: str):
        """
        Recording finalized (end time reached, or stopped by the user from
        the downloads panel). Marks the owning schedule COMPLETED.
        """
        schedule_id = self._schedule_for_recording(recording_id)
        if not schedule_id:
            return
        self._release(schedule_id)

        schedule = self._schedule_manager.get_schedule(schedule_id)
        if schedule and schedule.status == RecordingStatus.RECORDING:
            self._schedule_manager.update_status(
                schedule_id,
                RecordingStatus.COMPLETED,
                output_path=output_path
            )
            self.schedule_completed.emit(schedule_id, schedule.channel_name, output_path)
            logger.info(f"Scheduled recording completed: {schedule.channel_name}")

    def _on_recording_error(self, recording_id: str, error_message: str):
        """
        Recording failed. The download manager has already torn it down, so
        only the schedule bookkeeping is updated here.
        """
        schedule_id = self._schedule_for_recording(recording_id)
        if not schedule_id:
            return
        self._release(schedule_id)

        schedule = self._schedule_manager.get_schedule(schedule_id)
        if schedule:
            self._mark_failed(schedule, error_message)

    # ========================== Public API ==========================

    def cancel_schedule(self, schedule_id: str) -> bool:
        """
        Cancel a scheduled or active recording.

        Args:
            schedule_id: ID of the schedule to cancel.

        Returns:
            True if cancelled successfully.
        """
        schedule = self._schedule_manager.get_schedule(schedule_id)
        if not schedule or schedule.is_finished:
            return False

        if schedule_id in self._active_recordings:
            self._stop_recording(schedule_id, cancelled=True)
        else:
            # Pending, or a stale RECORDING entry this session does not own.
            self._schedule_manager.update_status(schedule_id, RecordingStatus.CANCELLED)
            self.schedule_cancelled.emit(schedule_id, schedule.channel_name)

        return True

    def get_upcoming_schedules(self, hours: int = 24) -> list:
        """
        Get schedules starting within the specified hours.

        Args:
            hours: Number of hours to look ahead.

        Returns:
            List of upcoming ScheduledRecording objects.
        """
        pending = self._schedule_manager.get_pending_schedules()
        return [
            s for s in pending
            if s.time_until_start <= hours * 3600
        ]
