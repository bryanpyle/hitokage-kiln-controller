import logging
import os

########################################################################
#
#   General options

### Logging
log_level = logging.INFO
log_format = '%(asctime)s %(levelname)s %(name)s: %(message)s'

### Server
listening_port = 8081

########################################################################
# Cost Information
#
# This is used to calculate a cost estimate before a run. It's also used
# to produce the actual cost during a run. My kiln has three
# elements that when my switches are set to high, consume 9460 watts.
kwh_rate        = 0.1336  # cost per kilowatt hour per currency_type to calculate cost to run job ## bryan - 13.36 cents per kwh in my area as of 2026-03
kw_elements     = 10.8 # total kiln wattage in kilowatts (240V × 45A) — used for cost calculation
kw_zone         = 3.6  # kilowatts per zone (240V × 15A) — used for per-zone watt-hour tracking
currency_type   = "$"   # Currency Symbol to show when calculating cost to run job

########################################################################
#
# Hardware Setup (uses BCM Pin Numbering)
#
# kiln-controller.py uses SPI interface from the blinka library to read
# temperature data from the adafruit-31855 or adafruit-31856.
# Blinka supports many different boards. I've only tested raspberry pi.
#
# First you must decide whether to use hardware spi or software spi.
# 
# Hardware SPI
#
# - faster
# - requires 3 specific GPIO pins be used on rpis
# - no pins are listed in this config file 
# 
# Software SPI
#
# - slower (which will not matter for reading a thermocouple
# - can use any GPIO pins
# - pins must be specified in this config file

#######################################
# SPI pins if you choose Hardware SPI #
#######################################
# On the raspberry pi, you MUST use predefined
# pins for HW SPI. In the case of the adafruit-31855, only 3 pins are used:
#
#    SPI0_SCLK = BCM pin 11 = CLK on the adafruit-31855
#    SPI0_MOSI = BCM pin 10 = not connected
#    SPI0_MISO = BCM pin 9  = D0 on the adafruit-31855
#   
# plus a GPIO output to connect to CS. You can use any GPIO pin you want.
# I chose gpio pin 5:
#
#    GPIO5    = BCM pin 5   = CS on the adafruit-31855
#
# Note that NO pins are configured in this file for hardware spi

# bryan - using software spi
#######################################
# SPI pins if you choose software spi #
#######################################
# For software SPI, you can choose any GPIO pins you like.
# You must connect clock, mosi, miso and cs each to a GPIO pin
# and configure them below based on your connections.

#######################################
# SPI is Autoconfigured !!!
#######################################
# whether you choose HW or SW spi, it is autodetected. If you list the PINs
# below, software spi is assumed.

#######################################
# Output to control the relay
#######################################
# A single GPIO pin is used to control a relay which controls the kiln.
# I use GPIO pin 23.

# SPI pins — BCM (GPIO) numbers, shared across all zones
# MAX31855 is read-only; MOSI is not connected but kept for reference
spi_sclk = 17   # CLK  — physical pin 11
spi_miso = 27   # DO   — physical pin 13
spi_cs   = 22   # CS fallback for single-zone / legacy — physical pin 15

# Single-zone legacy relay pin (ignored when zones list is defined below)
gpio_heat        = 23
gpio_heat_invert = False

#######################################
### Thermocouple breakout boards
#######################################
# There are only two breakoutboards supported. 
#   max31855 - only supports type K thermocouples
#   max31856 - supports many thermocouples
max31855 = 1
max31856 = 0

# here are the possible max-31856 thermocouple types
#   ThermocoupleType.B
#   ThermocoupleType.E
#   ThermocoupleType.J
#   ThermocoupleType.K
#   ThermocoupleType.N
#   ThermocoupleType.R
#   ThermocoupleType.S
#   ThermocoupleType.T

########################################################################
#
# If your kiln is above the starting temperature of the schedule when you 
# click the Start button... skip ahead and begin at the first point in 
# the schedule matching the current kiln temperature.
seek_start = True

########################################################################
#
# duty cycle of the entire system in seconds
# 
# Every N seconds a decision is made about switching the relay[s] 
# on & off and for how long. The thermocouple is read 
# temperature_average_samples times during and the average value is used.
sensor_time_wait = 2


########################################################################
#
#   PID parameters
#
# These parameters control kiln temperature change. These settings work
# well with the simulated oven. You must tune them to work well with 
# your specific kiln. Note that the integral pid_ki is
# inverted so that a smaller number means more integral action.
pid_kp = 10   # Proportional 25,200,200
pid_ki = 80   # Integral
pid_kd = 220.83497910261562 # Derivative

########################################################################
#
# Initial heating and Integral Windup
#
# this setting is deprecated and is no longer used. this happens by
# default and is the expected behavior.
stop_integral_windup = True

########################################################################
#
#   Simulation parameters
simulate = False
sim_t_env      = 65   # deg
sim_c_heat     = 500.0  # J/K  heat capacity of heat element
sim_c_oven     = 5000.0 # J/K  heat capacity of oven
sim_p_heat     = 5450.0 # W    heating power of oven
sim_R_o_nocool = 0.5   # K/W  thermal resistance oven -> environment
sim_R_o_cool   = 0.05   # K/W  " with cooling
sim_R_ho_noair = 0.1    # K/W  thermal resistance heat element -> oven
sim_R_ho_air   = 0.05   # K/W  " with internal air circulation

# if you want simulations to happen faster than real time, this can be
# set as high as 1000 to speed simulations up by 1000 times.
sim_speedup_factor = 1


########################################################################
#
#   Time and Temperature parameters
#
# If you change the temp_scale, all settings in this file are assumed to
# be in that scale.
temp_scale          = "f" # c = Celsius | f = Fahrenheit - Unit to display
time_scale_slope    = "h" # s = Seconds | m = Minutes | h = Hours - Slope displayed in temp_scale per time_scale_slope
time_scale_profile  = "m" # s = Seconds | m = Minutes | h = Hours - Enter and view target time in time_scale_profile

# emergency shutoff the profile if this temp is reached or exceeded.
# This just shuts off the profile. If your SSR is working, your kiln will
# naturally cool off. If your SSR has failed/shorted/closed circuit, this
# means your kiln receives full power until your house burns down.
# this should not replace you watching your kiln or use of a kiln-sitter
emergency_shutoff_temp = 2264 #cone 7

# If the current temperature is outside the pid control window,
# delay the schedule until it does back inside. This allows for heating
# and cooling as fast as possible and not continuing until temp is reached.
kiln_must_catch_up = True

# This setting is required. 
# This setting defines the window within which PID control occurs.
# Outside this window (N degrees below or above the current target)
# the elements are either 100% on because the kiln is too cold
# or 100% off because the kiln is too hot. No integral builds up
# outside the window. The bigger you make the window, the more
# integral you will accumulate. This should be a positive integer.
pid_control_window = 5 #degrees

# thermocouple offset
# If you put your thermocouple in ice water and it reads 36F, you can
# set set this offset to -4 to compensate.  This probably means you have a
# cheap thermocouple.  Invest in a better thermocouple.
thermocouple_offset=0

# number of samples of temperature to take over each duty cycle.
# The larger the number, the more load on the board. K type 
# thermocouples have a precision of about 1/2 degree C. 
# The median of these samples is used for the temperature.
temperature_average_samples = 10 

# Thermocouple AC frequency filtering - set to True if in a 50Hz locale, else leave at False for 60Hz locale
ac_freq_50hz = False

########################################################################
# Emergencies - or maybe not
########################################################################
# There are all kinds of emergencies that can happen including:
# - temperature is too high (emergency_shutoff_temp exceeded)
# - lost connection to thermocouple, or its board stopped responding
# - unknown error with thermocouple
# - too many errors in a short period from thermocouple
# but in some cases, you might want to ignore a specific error, log it,
# and continue running your profile instead of having the process die.
#
# You should only set these to True if you experience a problem
# and WANT to ignore it to complete a firing.
ignore_temp_too_high = False
ignore_tc_lost_connection = True
ignore_tc_cold_junction_range_error = False
ignore_tc_range_error = False
ignore_tc_cold_junction_temp_high = False
ignore_tc_cold_junction_temp_low = False
ignore_tc_temp_high = False
ignore_tc_temp_low = False
ignore_tc_voltage_error = False
ignore_tc_short_errors = True
ignore_tc_unknown_error = False

# This overrides all possible thermocouple errors and prevents the 
# process from exiting.
ignore_tc_too_many_errors = False

# Shut a zone off after this many seconds without a single good thermocouple
# reading. While there are no readings the last temperature stays frozen, so a
# zone that still needs heat would be heated blindly. This applies even to the
# errors ignored above: short dropouts are ignored, a lost thermocouple or a
# thermocouple board that stopped responding is not.
tc_no_reading_shutoff = 60

########################################################################
# automatic restarts - if you have a power brown-out and the raspberry pi
# reboots, this restarts your kiln where it left off in the firing profile.
# This only happens if power comes back before automatic_restart_window
# is exceeded (in minutes). The kiln-controller.py process must start
# automatically on boot-up for this to work.
# DO NOT put automatic_restart_state_file anywhere in /tmp. It could be
# cleaned up (deleted) by the OS on boot.
# The state file is written to disk every sensor_time_wait seconds (2s by default)
# and is written in the same directory as config.py.
automatic_restarts = True
automatic_restart_window = 15 # max minutes since power outage
automatic_restart_state_file = os.path.abspath(os.path.join(os.path.dirname( __file__ ),'state.json'))

########################################################################
# scheduled firings - a firing can be scheduled from the web UI to start
# at a specific date/time. The schedule is saved next to the automatic
# restart state file (KILN_STATE_DIR) so it survives a reboot. If the
# controller is offline at the scheduled time and comes back more than
# scheduled_start_late_window minutes late, the firing is NOT started
# and the UI shows it as missed.
scheduled_start_late_window = 15 # max minutes late a scheduled firing may start

########################################################################
# Home Assistant - the kiln can show up in Home Assistant by itself through
# an MQTT broker (for example the Mosquitto app). It only sends; nothing on
# the broker can control the kiln. Leave mqtt_host empty to turn it off.
# Set these with environment variables (see the bottom of this file) so the
# password never ends up in git.
mqtt_host = ""
mqtt_port = 1883
mqtt_username = ""
mqtt_password = ""
mqtt_kiln_url = "" # address of this web page, linked from Home Assistant

########################################################################
# load kiln profiles from this directory
# created a repo where anyone can contribute profiles. The objective is
# to load profiles from this repository by default.
# See https://github.com/jbruce12000/kiln-profiles
kiln_profiles_directory = os.path.abspath(os.path.join(os.path.dirname( __file__ ),"storage", "profiles")) 
#kiln_profiles_directory = os.path.abspath(os.path.join(os.path.dirname( __file__ ),'..','kiln-profiles','pottery')) 


########################################################################
# low temperature throttling of elements
# kiln elements have lots of power and tend to drastically overshoot
# at low temperatures. When under the set point and outside the PID
# control window and below throttle_below_temp, only throttle_percent
# of the elements are used max.
# To prevent throttling, set throttle_percent to 100.
throttle_below_temp = 300
throttle_percent = 20




########################################################################
# Multi-zone (optional)
#
# To control multiple independent zones, define `zones` as a list of dicts.
# Each zone should have its own SSR output pin and its own thermocouple
# chip-select (CS) pin. SPI SCLK/MISO/MOSI are shared.
#
# If `zones` is None/empty, kiln-controller falls back to the legacy
# single-zone config (gpio_heat + spi_cs).
#
# Example (Raspberry Pi / Blinka):
#
# zones = None
# 2-zone config — Zone 2 (Middle) and Zone 3 (Bottom) are wired.
# Shared SPI bus: CLK=GPIO17, DO/MISO=GPIO27.
# zones = [
#     {
#         "name": "Zone 2 (Middle)",
#         "gpio_heat": 24,       # SSR relay — physical pin 18
#         "gpio_heat_invert": False,
#         "spi_cs": 5,           # MAX31855 CS — physical pin 29
#     },
#     {
#         "name": "Zone 3 (Bottom)",
#         "gpio_heat": 23,       # SSR relay — physical pin 16
#         "gpio_heat_invert": False,
#         "spi_cs": 22,          # MAX31855 CS — physical pin 15
#         # "thermocouple_offset": 0,
#         # "pid_kp": 10,
#         # "pid_ki": 80,
#         # "pid_kd": 220.8,
#     },
# ]


zones = [
    {
        "name": "Zone 1 (Top)",
        "gpio_heat": 25,       # SSR relay — physical pin 22
        "gpio_heat_invert": False,
        "spi_cs": 6,           # MAX31855 CS — physical pin 31
    },
    {
        "name": "Zone 2 (Middle)",
        "gpio_heat": 24,       # SSR relay — physical pin 18
        "gpio_heat_invert": False,
        "spi_cs": 5,           # MAX31855 CS — physical pin 29
    },
    {
        "name": "Zone 3 (Bottom)",
        "gpio_heat": 23,       # SSR relay — physical pin 16
        "gpio_heat_invert": False,
        "spi_cs": 22,          # MAX31855 CS — physical pin 15 (your current test board)
        # "thermocouple_offset": 0,
        # "pid_kp": 10,
        # "pid_ki": 80,
        # "pid_kd": 220.8,
    },
]

########################################################################
# Environment variable overrides (Docker / containerized deployments)
#
# These are evaluated last so they always win over the values above.
# Supported variables:
#   KILN_SIMULATE=true|false   override the simulate flag
#   KILN_PORT=<int>            override listening_port
#   KILN_MQTT_HOST, KILN_MQTT_PORT, KILN_MQTT_USERNAME, KILN_MQTT_PASSWORD
#                              Home Assistant MQTT broker and login
#   KILN_URL                   override mqtt_kiln_url
########################################################################
import os as _env_os

_simulate_env = _env_os.environ.get("KILN_SIMULATE", "").strip().lower()
if _simulate_env in ("1", "true", "yes"):
    simulate = True
elif _simulate_env in ("0", "false", "no"):
    simulate = False

_port_env = _env_os.environ.get("KILN_PORT", "").strip()
if _port_env:
    try:
        listening_port = int(_port_env)
    except ValueError:
        pass

mqtt_host = _env_os.environ.get("KILN_MQTT_HOST", "").strip() or mqtt_host
mqtt_port = _env_os.environ.get("KILN_MQTT_PORT", "").strip() or mqtt_port
mqtt_username = _env_os.environ.get("KILN_MQTT_USERNAME", "").strip() or mqtt_username
mqtt_password = _env_os.environ.get("KILN_MQTT_PASSWORD", "") or mqtt_password
mqtt_kiln_url = _env_os.environ.get("KILN_URL", "").strip() or mqtt_kiln_url

# KILN_STATE_DIR — directory where automatic-restart state files are written.
# Set this to a Docker volume mount so state survives container updates.
# Default: same directory as config.py (original behaviour).
_state_dir_env = _env_os.environ.get("KILN_STATE_DIR", "").strip()
if _state_dir_env:
    automatic_restart_state_file = _env_os.path.join(
        _state_dir_env, "state.json"
    )