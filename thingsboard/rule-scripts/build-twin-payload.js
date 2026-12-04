// Include environment + all four outputs in the classroom Asset time series.
var payload = {};
Object.keys(msg).forEach(function(key) { if (key !== 'heat_model_samples') payload[key] = msg[key]; });
return {msg:payload, metadata:metadata, msgType:'POST_TELEMETRY_REQUEST'};

