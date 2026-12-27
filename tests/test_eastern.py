import unittest
from datetime import datetime, timedelta, timezone

from sc_copilot import eastern, game_backup, org_play, timed_reminders


def at(*when):
    return datetime(*when, tzinfo=timezone.utc).timestamp()


class EasternTests(unittest.TestCase):
    def test_daylight_saving_changes_at_two_in_the_morning(self):
        self.assertEqual(eastern.stamp(at(2027, 3, 14, 6, 59)), '2027-03-14 1:59 AM')
        self.assertEqual(eastern.stamp(at(2027, 3, 14, 7, 0)), '2027-03-14 3:00 AM')
        self.assertEqual(eastern.stamp(at(2027, 11, 7, 5, 59)), '2027-11-07 1:59 AM')
        self.assertEqual(eastern.stamp(at(2027, 11, 7, 6, 0)), '2027-11-07 1:00 AM')

    def test_matches_time_zone_data_where_there_is_some(self):
        try:
            from zoneinfo import ZoneInfo
            zone = ZoneInfo('America/New_York')
        except (ImportError, KeyError):
            self.skipTest('n/a on this platform: no time zone data')
        moment = datetime(2024, 1, 1, tzinfo=timezone.utc)
        while moment.year < 2032:
            self.assertEqual(eastern.wall(moment.timestamp()), moment.astimezone(zone).replace(tzinfo=None), moment)
            moment += timedelta(hours=7, minutes=13)

    def test_twelve_hour_clock(self):
        self.assertEqual([eastern.clock(datetime(2026, 12, 27, h, 5)) for h in (0, 9, 12, 21)],
                         ['12:05 AM', '9:05 AM', '12:05 PM', '9:05 PM'])
        self.assertEqual(eastern.clock(datetime(2026, 12, 27, 21, 5, 9), seconds=True), '9:05:09 PM')

    def test_clock_time_goes_back_to_the_same_moment(self):
        for moment in (datetime(2026, 12, 27, 20, 0), datetime(2027, 7, 1, 0, 30)):
            self.assertEqual(eastern.wall(eastern.epoch(moment)), moment)
        self.assertEqual(eastern.epoch(datetime(2027, 11, 7, 1, 30)), at(2027, 11, 7, 5, 30))

    def test_saved_utc_stamps_are_shown_in_eastern(self):
        self.assertEqual(eastern.shown('2026-12-27 20:05 UTC'), '2026-12-27 3:05 PM ET')
        self.assertEqual(eastern.shown('2027-07-01T02:00:00+00:00'), '2027-06-30 10:00 PM ET')
        self.assertEqual(eastern.shown('2026-12-27T20:05:09Z', True), '2026-12-27 3:05:09 PM ET')
        for other in ('Locked', 'Time unknown', '2026-12-27 20:05', None):
            self.assertEqual(eastern.shown(other), other)

    def test_times_the_player_gives_are_eastern(self):
        self.assertEqual(org_play.start('2026-12-27 8:00 PM'), at(2026, 12, 28, 1, 0))
        self.assertEqual(org_play.start('2026-12-27 20:00'), at(2026, 12, 28, 1, 0))
        now = at(2026, 12, 28, 0, 0)                                     # 7:00 PM Eastern
        self.assertEqual(timed_reminders.parse('remind me at 8:30 pm to log off', now), ('add', 5400, 'log off'))

    def test_reminder_in_the_repeated_hour_is_ahead(self):
        now = at(2027, 11, 7, 6, 10)                                     # the second 1:10 AM
        seconds = timed_reminders.clock_seconds('1', '30', 'am', now)
        self.assertEqual(seconds, 1200)

    def test_next_repeated_time_can_read_earlier_on_the_clock(self):
        now = at(2027, 11, 7, 5, 45)
        self.assertEqual(timed_reminders.clock_seconds('1','30','am',now),2700)
        self.assertEqual(timed_reminders.clock_seconds('1','30','am',at(2027,11,7,6,45)),85500)

    def test_missing_hour_cannot_silently_shift_a_reminder_or_operation(self):
        with self.assertRaisesRegex(ValueError,'does not exist'):
            org_play.start('2027-03-14 2:30 AM')
        for now in (at(2027,3,14,4,0),at(2027,3,14,6,15)):
            self.assertEqual(timed_reminders.parse('remind me at 2:30 am to land',now)[0],'error')
        self.assertEqual(timed_reminders.clock_seconds('3','30','am',at(2027,3,14,6,30)),3600)

    def test_backup_folder_names_are_shown_twelve_hour(self):
        self.assertEqual(game_backup.title('2026-12-27 15.05.09 (2)'), '2026-12-27 3:05:09 PM (2)')
        self.assertEqual(game_backup.title('mine'), 'mine')


if __name__ == '__main__':
    unittest.main()
