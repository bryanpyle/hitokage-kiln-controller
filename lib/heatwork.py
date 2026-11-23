"""Read-only cone estimates from measured temperature and elapsed time."""

from collections import deque
from itertools import islice
from math import isfinite


# Orton regular self-supporting cones. Columns are °F at 27, 108, and 270 °F/h.
# https://corp.paragonweb.com/wp-content/uploads/Orton_Temps_degreeF.pdf
CONE_TEMPERATURES = (
    ("022", None, 1087, 1094),
    ("021", None, 1112, 1143),
    ("020", None, 1159, 1180),
    ("019", 1213, 1252, 1283),
    ("018", 1267, 1319, 1353),
    ("017", 1301, 1360, 1405),
    ("016", 1368, 1422, 1465),
    ("015", 1382, 1456, 1504),
    ("014", 1395, 1485, 1540),
    ("013", 1485, 1539, 1582),
    ("012", 1549, 1582, 1620),
    ("011", 1575, 1607, 1641),
    ("010", 1636, 1657, 1679),
    ("09", 1665, 1688, 1706),
    ("08", 1692, 1728, 1753),
    ("07", 1764, 1789, 1809),
    ("06", 1798, 1828, 1855),
    ("05½", 1839, 1859, 1877),
    ("05", 1870, 1888, 1911),
    ("04", 1915, 1945, 1971),
    ("03", 1960, 1987, 2019),
    ("02", 1972, 2016, 2052),
    ("01", 1999, 2046, 2080),
    ("1", 2028, 2079, 2109),
    ("2", 2034, 2088, 2127),
    ("3", 2039, 2106, 2138),
    ("4", 2086, 2124, 2161),
    ("5", 2118, 2167, 2205),
    ("5½", 2133, 2197, 2237),
    ("6", 2165, 2232, 2269),
    ("7", 2194, 2262, 2295),
    ("8", 2212, 2280, 2320),
    ("9", 2235, 2300, 2336),
    ("10", 2284, 2345, 2381),
    ("11", 2322, 2361, 2399),
    ("12", 2345, 2383, 2419),
    ("13", 2389, 2428, 2458),
    ("14", 2464, 2489, 2523),
)
REFERENCE_RATES = (27, 108, 270)
PEAK_WINDOW_F = 180
MIN_CHART_TEMP_F = CONE_TEMPERATURES[0][2]


def estimate_cone(peak_f, rate_f_per_hour):
    """Interpolate chart temperatures and return the nearest cone and its position."""
    if not REFERENCE_RATES[0] <= rate_f_per_hour <= REFERENCE_RATES[-1]:
        return None

    low = 0 if rate_f_per_hour < REFERENCE_RATES[1] else 1
    low_rate, high_rate = REFERENCE_RATES[low:low + 2]
    rate_fraction = (rate_f_per_hour - low_rate) / (high_rate - low_rate)
    previous = None
    for index, (cone, *temperatures) in enumerate(CONE_TEMPERATURES):
        low_temp, high_temp = temperatures[low:low + 2]
        if low_temp is None or high_temp is None:
            continue
        threshold = low_temp + rate_fraction * (high_temp - low_temp)
        if peak_f == threshold:
            return {"cone": cone, "rank": index}
        if peak_f < threshold:
            if previous is None:
                return None
            previous_cone, previous_index, previous_threshold = previous
            fraction = (peak_f - previous_threshold) / (threshold - previous_threshold)
            return {
                "cone": previous_cone if fraction < 0.5 else cone,
                "rank": previous_index + fraction * (index - previous_index),
            }
        previous = (cone, index, threshold)
    return None


def _seconds_above(first, second, threshold):
    first_time, first_temp = first
    second_time, second_temp = second
    duration = second_time - first_time
    colder, hotter = sorted((first_temp, second_temp))
    if colder >= threshold:
        return duration
    if hotter <= threshold:
        return 0.0
    return duration * (hotter - threshold) / (hotter - colder)


class HeatworkMonitor:
    """Track one zone's firing and early cooldown independently of schedule time."""

    def __init__(self, temp_scale, sample_interval, speedup=1, track_cooldown=True):
        self._celsius = temp_scale.lower() == "c"
        self._max_sample_gap = 3 * sample_interval
        self._speedup = speedup
        self._track_cooldown = track_cooldown
        self._start(None, None)

    def _start(self, firing, sampled_at):
        self._firing = firing
        self._started_at = sampled_at
        self._ended_at = None
        self._complete = False
        self._peak = float("-inf")
        self._samples = deque()
        self._seconds = 0.0
        self._estimate = None
        self._outside_chart = False

    def observe(self, sampled_at, temperature, firing, manual_heat=False):
        if firing is not None and firing is not self._firing:
            self._start(firing, sampled_at)
        if self._started_at is None:
            return None
        if not self._complete:
            if firing is None and self._ended_at is None:
                self._ended_at = sampled_at
            if self._ended_at is not None and manual_heat:
                self._estimate = None
                self._outside_chart = False
                self._complete = True
                self._samples.clear()
            else:
                self._sample(sampled_at, temperature)

        phase = "firing"
        if self._ended_at is not None:
            phase = "complete" if self._complete else "cooling"
        return {
            "started_at": self._started_at,
            "ended_at": self._ended_at,
            "phase": phase,
            "estimate": self._estimate,
            "outside_chart": self._outside_chart,
        }

    def _sample(self, sampled_at, temperature):
        valid_temperature = isfinite(temperature)
        if not valid_temperature or (
            self._samples and sampled_at - self._samples[-1][0] > self._max_sample_gap
        ):
            # Require a measured ascent through the full peak window after a gap.
            self._samples.clear()
            self._seconds = 0.0

        self._estimate = None
        self._outside_chart = False
        if not valid_temperature:
            return

        temp_f = temperature * 9 / 5 + 32 if self._celsius else temperature
        sample = (sampled_at, temp_f)
        if temp_f > self._peak:
            self._peak = temp_f
            threshold = self._peak - PEAK_WINDOW_F
            self._samples.append(sample)
            # A higher peak moves the window. Keep the first crossing and the
            # samples above it so exposure can be recalculated at the new threshold.
            while len(self._samples) > 1 and self._samples[0][1] < threshold and self._samples[1][1] <= threshold:
                self._samples.popleft()
            self._seconds = sum(
                _seconds_above(first, second, threshold)
                for first, second in zip(self._samples, islice(self._samples, 1, None))
            )
        else:
            threshold = self._peak - PEAK_WINDOW_F
            if self._samples:
                self._seconds += _seconds_above(self._samples[-1], sample, threshold)
            self._samples.append(sample)

        if self._peak >= MIN_CHART_TEMP_F and self._samples[0][1] <= threshold and self._seconds > 0:
            # Orton's effective rate includes time spent near peak while heating,
            # soaking, and cooling. The speedup only applies to simulated samples.
            rate = round(PEAK_WINDOW_F * 3600 / (self._seconds * self._speedup), 3)
            self._estimate = estimate_cone(self._peak, rate)
            self._outside_chart = self._estimate is None

        if self._ended_at is not None and (
            not self._track_cooldown or self._peak < MIN_CHART_TEMP_F or temp_f <= threshold
        ):
            self._outside_chart = self._outside_chart or self._peak < MIN_CHART_TEMP_F
            self._complete = True
            self._samples.clear()
