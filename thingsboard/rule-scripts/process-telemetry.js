// ThingsBoard transformation node: incoming Device telemetry + enriched metadata.
function n(v, fallback) { var x = Number(v); return v !== null && v !== undefined && v !== '' && isFinite(x) ? x : fallback; }
function b(v) { return v === true || v === 'true' || v === 1 || v === '1'; }
function prev(key, fallback) {
    var v = metadata[key];
    if (v === null || v === undefined || v === '') return fallback;
    try { var obj = JSON.parse(v); return obj && obj.value !== undefined ? obj.value : obj; } catch (e) { return v; }
}
function config(key, fallback) { return n(metadata['ss_' + key], fallback); }
// Fit the DHT22 trend with ordinary least squares over consecutive one-minute
// samples. Multiple RPC/counter packets in one minute count as one sample.
function forecastHeat(temperature, timestamp, threshold, samples) {
    try { samples = typeof samples === 'string' ? JSON.parse(samples) : samples; }
    catch (e) { samples = []; }
    var minute = Math.floor(timestamp / 60000), points = [];
    if (isFinite(temperature)) {
        if (Array.isArray(samples)) {
            points = samples.filter(function(point) {
                return Array.isArray(point) && typeof point[0] === 'number' && point[0] % 1 === 0 && point[0] >= minute - 14
                    && point[0] < minute && typeof point[1] === 'number' && isFinite(point[1]);
            });
        }
        points.push([minute, temperature]);
        // Restart after an offline period or a missing minute in the sensor history.
        var start = points.length - 1;
        // ThingsBoard's Nashorn sandbox requires braces on loops.
        while (start > 0 && points[start][0] - points[start - 1][0] === 1) {
            start--;
        }
        points = points.slice(start);
    }
    var result = {status: 'collecting', samples: points.length};
    if (points.length < 10) return {points: points, result: result};

    var meanX = (points.length - 1) / 2, meanY = 0;
    points.forEach(function(point) { meanY += point[1] / points.length; });
    var covariance = 0, variance = 0;
    points.forEach(function(point, index) {
        covariance += (index - meanX) * (point[1] - meanY);
        variance += Math.pow(index - meanX, 2);
    });
    var slope = covariance / variance;
    var fitted = meanY + slope * meanX;
    var residual = points.reduce(function(total, point, index) {
        return total + Math.pow(point[1] - meanY - slope * (index - meanX), 2);
    }, 0);
    if (Math.sqrt(residual / points.length) > 0.5 || Math.abs(slope) > 0.4) {
        result.status = 'unstable';
        return {points: points, result: result};
    }
    function round(value) { return Math.round(value * 10) / 10; }
    // Exclude floating-point noise at a whole-minute boundary.
    var crosses = slope > 0 && temperature < threshold ? Math.ceil((threshold - fitted) / slope - 1e-9) : null;
    result = {status: 'ready', samples: points.length, threshold: threshold,
        at10: round(fitted + slope * 10), at15: round(fitted + slope * 15),
        minutes: crosses !== null && crosses <= 15 ? Math.max(1, crosses) : null};
    return {points: points, result: result};
}
var now = n(metadata.ts, Date.now());
var faults = [];
function fault(type, score, details) { faults.push({type:type, score:score, details:details}); }
var temp = n(msg.temperature, NaN);
var valid = b(msg.sensor_valid) && isFinite(temp) && temp >= -40 && temp <= 80;
var invalidCount = valid ? 0 : n(prev('invalid_count', 0), 0) + 1;
if (invalidCount >= 3) fault('INVALID_SENSOR', 80, {samples:invalidCount});
if (valid) {
    if (temp > config('temp_critical_high', 32)) fault('HIGH_TEMPERATURE', 90, {value:temp});
    else if (temp > config('temp_warn_high', 28)) fault('HIGH_TEMPERATURE', 40, {value:temp});
    else if (temp < config('temp_warn_low', 18)) fault('LOW_TEMPERATURE', 35, {value:temp});
}
var forecast = forecastHeat(valid ? temp : NaN, now, config('temp_warn_high', 28), prev('heat_model_samples', []));
msg.heat_model_samples = JSON.stringify(forecast.points);
msg.heat_forecast = JSON.stringify(forecast.result);
if (forecast.result.minutes !== undefined && forecast.result.minutes !== null) {
    fault('HEAT_FORECAST', 20, forecast.result);
}
var rssi = n(msg.rssi, -127);
if (rssi <= config('weak_rssi_critical', -90)) fault('WEAK_SIGNAL', 80, {rssi:rssi});
else if (rssi <= config('weak_rssi_warning', -85)) fault('WEAK_SIGNAL', 30, {rssi:rssi});
var mismatched = [];
for (var i = 1; i <= 4; i++) {
    var key = 'light' + i + '_state';
    var expected = metadata['ss_expected_' + key];
    var commandTs = config('expected_light' + i + '_ts', 0);
    if (commandTs > 0 && expected !== undefined && expected !== null && now - commandTs >= 10000 && b(msg[key]) !== b(expected)) mismatched.push(key);
    msg['expected_' + key] = commandTs <= 0 || expected === undefined || expected === null ? b(msg[key]) : b(expected);
}
var mode = String(msg.fan_mode || 'AUTO').toUpperCase();
if (mode === 'MANUAL' && config('expected_fan_ts', 0) > 0 && metadata.ss_expected_fan_state !== undefined &&
    now - config('expected_fan_ts', 0) >= 10000 && b(msg.fan_state) !== b(metadata.ss_expected_fan_state)) mismatched.push('fan_state');
var mismatchCount = mismatched.length ? n(prev('actuator_mismatch_count', 0), 0) + 1 : 0;
if (mismatchCount >= config('actuator_mismatch_samples', 3)) fault('ACTUATOR_MISMATCH', 70, {outputs:mismatched, samples:mismatchCount});
var best = {type:'NONE', score:0, details:{}};
var names = [];
for (var j = 0; j < faults.length; j++) { names.push(faults[j].type); if (faults[j].score > best.score) best = faults[j]; }
var previousState = String(prev('observed_state', 'INIT'));
var recovery = best.score === 0 && previousState !== 'NORMAL' ? n(prev('recovery_count', 0), 0) + 1 : 0;
var state = best.score >= 50 ? 'ANOMALY' : best.score >= 20 ? 'WARNING' :
    previousState === 'NORMAL' || recovery >= 3 ? 'NORMAL' : 'RECOVERY';
msg.online = true;
msg.last_seen = now;
msg.observed_state = state;
msg.expected_state = 'NORMAL';
msg.state_match = state === 'NORMAL';
msg.health_score = Math.max(0, 100 - best.score);
msg.anomaly_score = best.score;
msg.anomaly = best.score > 0;
msg.anomaly_type = best.type;
msg.active_anomalies = JSON.stringify(names);
msg.anomaly_details = JSON.stringify(best.details);
msg.invalid_count = invalidCount;
msg.actuator_mismatch_count = mismatchCount;
msg.recovery_count = recovery;
msg.lights_on_count = 0;
for (var k = 1; k <= 4; k++) {
    if (b(msg['light'+k+'_state'])) msg.lights_on_count++;
}
metadata.prevAlarmType = String(prev('anomaly_type', 'NONE'));
metadata.alarmType = best.type;
metadata.alarmSeverity = best.score >= 80 ? 'CRITICAL' : best.score >= 50 ? 'MAJOR' : 'WARNING';
return {msg:msg, metadata:metadata, msgType:msgType};

