const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');

const scripts = path.join(__dirname, '../thingsboard/rule-scripts');
function loadRule(name) {
    return new Function('msg', 'metadata', 'msgType', readFileSync(path.join(scripts, name), 'utf8'));
}
const processTelemetry = loadRule('process-telemetry.js');
const offlineState = loadRule('offline-state.js');
const firstMinute = 29_900_000;

function sample(minute, temperature, previous, overrides = {}) {
    const metadata = {ts: (firstMinute + minute) * 60_000, ...overrides};
    if (previous) metadata.heat_model_samples = JSON.stringify({value: previous.heat_model_samples});
    return processTelemetry({temperature, sensor_valid: temperature !== null, rssi: -55},
        metadata, 'POST_TELEMETRY_REQUEST').msg;
}

function samples(count, temperatureAt, overrides) {
    let previous;
    for (let i = 0; i < count; i++) previous = sample(i, temperatureAt(i), previous, overrides);
    return previous;
}

function forecast(result) {
    return JSON.parse(result.heat_forecast);
}

test('AI01: nine minutes warm up; ten valid minutes produce a forecast', () => {
    assert.deepEqual(forecast(samples(9, () => 26)), {status: 'collecting', samples: 9});
    assert.equal(forecast(samples(10, () => 26)).status, 'ready');
});

test('AI02: a rising trend forecasts both horizons and raises an early warning', () => {
    const result = samples(15, i => 25.2 + 0.1 * i);
    assert.equal(forecast(result).at10, 27.6);
    assert.equal(forecast(result).at15, 28.1);
    assert.equal(forecast(result).minutes, 14);
    assert.equal(result.anomaly_type, 'HEAT_FORECAST');
});

test('AI03: a threshold crossing at exactly fifteen minutes is included', () => {
    const result = samples(15, i => 25.1 + 0.1 * i);
    assert.equal(forecast(result).at15, 28);
    assert.equal(forecast(result).minutes, 15);
    assert.equal(result.anomaly_type, 'HEAT_FORECAST');
});

test('AI04: a crossing after fifteen minutes is excluded even when display rounds to the threshold', () => {
    const result = samples(15, i => 25.0999 + 0.1 * i);
    assert.equal(forecast(result).at15, 28);
    assert.equal(forecast(result).minutes, null);
    assert.equal(result.anomaly_type, 'NONE');
});

test('AI05: once the threshold is reached, readings no longer trigger advance warnings', () => {
    const atThreshold = samples(15, i => i === 14 ? 28 : 26.6 + 0.1 * i);
    assert.equal(forecast(atThreshold).minutes, null);
    assert.equal(atThreshold.anomaly_type, 'NONE');
    const aboveThreshold = sample(15, 28.1, atThreshold);
    assert.equal(aboveThreshold.anomaly_type, 'HIGH_TEMPERATURE');
});

test('AI06: stable, falling and erratic temperature do not raise heat forecasts', () => {
    assert.equal(forecast(samples(15, () => 27)).at15, 27);
    assert.equal(forecast(samples(15, () => 27)).minutes, null);
    assert.equal(forecast(samples(15, i => 27 - 0.1 * i)).minutes, null);
    assert.equal(forecast(samples(15, i => i % 2 ? 26 : 24)).status, 'unstable');
});

test('AI07: samples within the same minute replace it and the window keeps only fifteen', () => {
    const previous = samples(15, () => 26);
    const repeated = sample(14, 26.1, previous);
    const points = JSON.parse(repeated.heat_model_samples);
    assert.equal(points.length, 15);
    assert.deepEqual(points[14], [firstMinute + 14, 26.1]);
    assert.equal(JSON.parse(sample(15, 26.2, repeated).heat_model_samples)[0][0], firstMinute + 1);
});

test('AI08: gap, invalid sensor or offline event reset forecast warmup', () => {
    const previous = samples(15, i => 25.2 + 0.1 * i);
    assert.equal(forecast(sample(16, 27, previous)).samples, 1);
    assert.equal(forecast(sample(15, null, previous)).samples, 0);
    const offline = offlineState({}, {anomaly_type: '"HEAT_FORECAST"'}, 'INACTIVITY_EVENT').msg;
    assert.equal(forecast(offline).status, 'offline');
    assert.equal(forecast(sample(15, 27, offline)).samples, 1);
});

test('AI09: the forecast follows the configured ThingsBoard temperature threshold', () => {
    const result = samples(15, i => 25.2 + 0.1 * i, {ss_temp_warn_high: '29'});
    assert.equal(forecast(result).threshold, 29);
    assert.equal(forecast(result).minutes, null);
});
