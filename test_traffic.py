import unittest, sqlite3
from contextlib import closing
from traffic import match, clean, fixture, fetch, AGG, ROADS


class DataTests(unittest.TestCase):
    def test_projected_distance_at_boundary(self):
        self.assertEqual(match(330000, 4310050), "R01")
        self.assertIsNone(match(330000, 4310051))

    def test_endpoints(self):
        self.assertEqual(match(329970, 4310040), "R01")
        self.assertIsNone(match(329969, 4310040))

    def test_first_valid_wins(self):
        rows = [[1, 12, 331000, 4310000, s] for s in (-1, 0, 180)]
        good, bad = clean(rows)
        self.assertEqual(good, [[1, 12, "R01", 0]])
        self.assertEqual([x[-1] for x in bad], ["invalid_speed", "duplicate"])

    def test_speed_boundaries(self):
        good, bad = clean(
            [[i, 5, 331000, 4310000, s] for i, s in enumerate([0, 180, 181])]
        )
        self.assertEqual([x[-1] for x in good], [0, 180])
        self.assertEqual(len(bad), 1)

    def test_coverage(self):
        good, bad = clean(fixture())
        self.assertEqual(len({(r[1], r[2]) for r in good}), 1440 * len(ROADS))
        self.assertEqual(len(set(r[0] for r in good)), 34560)

    def test_page_boundary(self):
        rows = [[i] for i in range(1001)]
        self.assertEqual(list(fetch(rows)), rows)

    def test_hour_boundary_and_exactly_half_limit(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE roads(road TEXT, limit_kmh INTEGER);
                CREATE TABLE events(road TEXT, minute INTEGER, speed INTEGER);
                INSERT INTO roads VALUES ('R01', 60);
                INSERT INTO events VALUES ('R01',59,29), ('R01',60,30);
            """)
            self.assertEqual(
                db.execute(AGG).fetchall(), [("R01", 0, 1, 29, 1), ("R01", 1, 1, 30, 0)]
            )


if __name__ == "__main__":
    unittest.main()
