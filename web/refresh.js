const REFRESH_INTERVAL_LIMITS = {
  minutes: 10080,
  hours: 596,
};

function maxRefreshInterval(unit) {
  const maximum = REFRESH_INTERVAL_LIMITS[unit];
  if (maximum === undefined) throw new RangeError("Refresh unit must be minutes or hours");
  return maximum;
}

function refreshIntervalMilliseconds(value, unit) {
  maxRefreshInterval(unit);
  if (!Number.isInteger(value) || value < 1 || value > REFRESH_INTERVAL_LIMITS[unit]) {
    throw new RangeError(`Refresh interval must be between 1 and ${REFRESH_INTERVAL_LIMITS[unit]} ${unit}`);
  }
  return value * (unit === "hours" ? 60 * 60 * 1000 : 60 * 1000);
}

globalThis.ZmkBatteryRefresh = {
  maxRefreshInterval,
  refreshIntervalMilliseconds,
};
