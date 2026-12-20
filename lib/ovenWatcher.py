import threading,logging,json,time,datetime
import config
from lib.heatwork import HeatworkMonitor
log = logging.getLogger(__name__)

class OvenWatcher(threading.Thread):
    def __init__(self, oven, history=None):
        self.history = history  # FiringHistory shared by all zones, or None
        self._hist_profile = None  # profile object of the run being recorded
        self._hist_firing_id = None  # latest firing for this zone (heatwork keeps updating after it ends)
        self._hist_last_tick = None
        self.latest_state = None  # most recent reading, with heatwork; read by KilnSummary
        self.last_profile = None
        self.last_log = []
        self.started = None
        self.recording = False
        self.observers = []
        threading.Thread.__init__(self)
        self.daemon = True
        self.oven = oven
        self.heatwork = HeatworkMonitor(
            config.temp_scale,
            oven.time_step,
            speedup=getattr(oven, "speedup_factor", 1),
            track_cooldown=not config.simulate,
        )
        self.start()

# FIXME - need to save runs of schedules in near-real-time
# FIXME - this will enable re-start in case of power outage
# FIXME - re-start also requires safety start (pausing at the beginning
# until a temp is reached)
# FIXME - re-start requires a time setting in minutes.  if power has been
# out more than N minutes, don't restart
# FIXME - this should not be done in the Watcher, but in the Oven class

    def run(self):
        while True:
            profile = self.oven.profile
            oven_state = self.oven.get_state()
            active = oven_state["state"] in ("RUNNING", "PAUSED")
            # Skip a sample if a firing started or ended while the state was read.
            if profile is self.oven.profile and active == (profile is not None):
                try:
                    oven_state["heatwork"] = self.heatwork.observe(
                        time.monotonic(),
                        oven_state["temperature"],
                        profile,
                        manual_heat=not active and oven_state["heat"] > 0,
                    )
                except Exception:
                    log.exception("Could not estimate heatwork for %s", oven_state["zone_name"])
                self._update_history(profile, active, oven_state)
           
            self.latest_state = oven_state
            # record state for any new clients that join
            if oven_state.get("state") == "RUNNING":
                self.last_log.append(oven_state)
            else:
                self.recording = False
            self.notify_all(oven_state)
            time.sleep(self.oven.time_step)

    def _update_history(self, profile, active, state):
        """Turn this zone's run transitions into firing-history events."""
        if self.history is None:
            return
        try:
            zone_id = self.oven.zone_id
            if self._hist_profile is not None and profile is not self._hist_profile:
                end = self.oven.last_run_end
                if end and end["profile"] is self._hist_profile:
                    self.history.zone_ended(zone_id, end["reason"], end["detail"], end)
                else:
                    self.history.zone_ended(zone_id, "stopped")
                self._hist_profile = None

            if active and self._hist_profile is None:
                self._hist_profile = profile
                self._hist_last_tick = None
                self._hist_firing_id = self.history.zone_started(
                    zone_id,
                    self.oven.zone_name,
                    profile.name,
                    profile.data,
                    start_minute=state["runtime"] / 60,
                    trigger=self.oven.trigger or "manual",
                )

            if active:
                # Schedule time spent waiting for the kiln to catch up, scaled
                # like runtime so it is meaningful in the simulator too.
                now = time.monotonic()
                elapsed = 0.0 if self._hist_last_tick is None else min(now - self._hist_last_tick, 3 * self.oven.time_step)
                self._hist_last_tick = now
                speedup = getattr(self.oven, "speedup_factor", 1)
                self.history.zone_sample(
                    zone_id,
                    state["temperature"],
                    catch_up_seconds=elapsed * speedup if state["catching_up"] and state["state"] == "RUNNING" else 0.0,
                    runtime=state["runtime"],
                    wh=state["wh"],
                )

            if self._hist_firing_id and state.get("heatwork"):
                self.history.zone_heatwork(self._hist_firing_id, zone_id, state["heatwork"])
        except Exception:
            log.exception("Could not update firing history for %s", state.get("zone_name"))

    def lastlog_subset(self,maxpts=50):
        '''send about maxpts from lastlog by skipping unwanted data'''
        totalpts = len(self.last_log)
        if (totalpts <= maxpts):
            return self.last_log
        every_nth = int(totalpts / (maxpts - 1))
        return self.last_log[::every_nth]

    def record(self, profile):
        self.last_profile = profile
        self.last_log = []
        self.started = datetime.datetime.now()
        self.recording = True
        #we just turned on, add first state for nice graph
        self.last_log.append(self.oven.get_state())

    def add_observer(self,observer):
        if self.last_profile:
            p = {
                "name": self.last_profile.name,
                "data": self.last_profile.data, 
                "type" : "profile"
            }
        else:
            p = None
        
        backlog = {
            'type': "backlog",
            'profile': p,
            'log': self.lastlog_subset(),
            #'started': self.started
        }
        print(backlog)
        backlog_json = json.dumps(backlog)
        try:
            print(backlog_json)
            observer.send(backlog_json)
        except:
            log.error("Could not send backlog to new observer")
        
        self.observers.append(observer)

    def notify_all(self,message):
        message_json = json.dumps(message)
        log.debug("sending to %d clients: %s"%(len(self.observers),message_json))

        for wsock in self.observers:
            if wsock:
                try:
                    wsock.send(message_json)
                except:
                    log.error("could not write to socket %s"%wsock)
                    self.observers.remove(wsock)
            else:
                self.observers.remove(wsock)
