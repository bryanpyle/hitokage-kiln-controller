start a run

    curl -d '{"cmd":"run", "profile":"cone-05-long-bisque"}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api

start a run (specific zone)

    curl -d '{"cmd":"run", "zone": 2, "profile":"cone-05-long-bisque"}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api

skip the first part of a run
restart the kiln on a specific profile and start at minute 60

    curl -d '{"cmd":"run", "profile":"cone-05-long-bisque","startat":60}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api

stop a schedule

    curl -d '{"cmd":"stop"}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api

post a memo

    curl -d '{"cmd":"memo", "memo":"some significant message"}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api

stats for currently running schedule

    curl -X GET http://0.0.0.0:8081/api/stats

stats for a specific zone

    curl -X GET 'http://0.0.0.0:8081/api/stats?zone=1'

summary of the whole kiln: status, current and next segment, progress, estimated
end, cost, problems, the last and next firing, and every zone. Times are Unix
seconds; `firing` is `null` while idle. Home Assistant gets the same data, see
[home_assistant.md](home_assistant.md)

    curl http://0.0.0.0:8081/api/summary

pause a run (maintain current temperature until resume)

    curl -d '{"cmd":"pause"}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api

pause a run (specific zone)

    curl -d '{"cmd":"pause", "zone": 1}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api

resume a paused run
    
    curl -d '{"cmd":"resume"}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api

resume a paused run (specific zone)

    curl -d '{"cmd":"resume", "zone": 1}' -H "Content-Type: application/json" -X POST http://0.0.0.0:8081/api

firing history: the most recent firings, newest first (default 50, max 500).
Each record has the profile points as fired, start/end times, the result
(completed / stopped / emergency / interrupted) and, per zone, the peak
temperature, time spent catching up, energy used and heatwork cone estimate

    curl 'http://0.0.0.0:8081/api/history?limit=5'

The same data is stored in `firing-history.json` in `KILN_STATE_DIR`
(`/app/state-data` in Docker):

    docker exec hitokage-kiln cat /app/state-data/firing-history.json

## profile names and tags

`name` is a profile's unique ID, and is what every API call takes. Profiles can also have:

* `display_name` - readable name shown in the UI (defaults to `name`)
* `category` - `"bisque"` or `"glaze"`; leave out for other profiles
* `favorite` - `true` lists the profile first in the selection menu
* `segment_names` - custom names for the profile's segments, one per pair of
  neighbouring points, with `null` for an automatic name. Ignored if the count
  doesn't match the points

These can be set in the profile editor or in the profile's JSON file.
