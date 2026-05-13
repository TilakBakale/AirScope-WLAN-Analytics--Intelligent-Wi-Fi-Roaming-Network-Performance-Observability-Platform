# AirScope WLAN Analytics - Intelligent Wi-Fi Roaming & Network Performance Observability Platform

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![Windows](https://img.shields.io/badge/platform-windows-lightgrey.svg)](https://www.microsoft.com/en-us/windows/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A comprehensive real-time Wi-Fi roaming detection and performance monitoring platform for Windows that intelligently observes WLAN behavior, continuously collects telemetry, analyzes network anomalies, detects handoff events, and provides intelligent alerts through an interactive Dash-based observability dashboard.

## Table of Contents

- [Quick Start](#quick-start)
- [What is WLAN Roaming & Performance Monitor?](#what-is-wlan-roaming--performance-monitor)
- [Architecture Overview](#architecture-overview)
- [Project Structure](#project-structure)
- [Key Features](#key-features)
- [Installation](#installation)
- [Running the Monitor](#running-the-monitor)
- [Dashboard Features](#dashboard-features)
- [Data Export & Analysis](#data-export--analysis)
- [Configuration Guide](#configuration-guide)
- [Alert Types & Thresholds](#alert-types--thresholds)
- [Database Schema](#database-schema)
- [Learning Outcomes](#learning-outcomes)
- [Requirements](#requirements)
- [License](#license)

## Quick Start

### Setup

```bash
# Navigate to project directory
cd WLAN

# Create and activate virtual environment (recommended)
python -m venv .venv
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the full monitor with dashboard
python main.py

# Dashboard accessible at http://127.0.0.1:8050
```

### Quick Start Commands

```bash
# Run dashboard only (no background collection)
python main.py --dashboard-only

# Export data from last 24 hours
python main.py --export --hours 24

# Use custom config
python main.py --config custom_config.yaml
```

## What is AirScope WLAN Analytics?

AirScope is an intelligent **Wi-Fi interface monitoring, roaming detection, and network performance observability platform** designed for Windows environments. It continuously:

- **Real-time Telemetry Collection**: Captures WLAN interface statistics (SSID, BSSID, RSSI, signal strength, channel, data rates)
- **Roaming Detection**: Identifies when a device switches between access points (including "ping-pong" roaming anomalies)
- **Performance Metrics**: Measures latency (via PING), throughput, and packet loss to external targets
- **Intelligent Alerts**: Generates actionable alerts for signal degradation, connection drops, and performance anomalies
- **Interactive Visualization**: Real-time dashboard showing network metrics, roaming events, and historical trends
- **Data Persistence**: SQLite database with automated exports to CSV/JSON for further analysis

### Core Capabilities

| Feature | Description |
|---------|-------------|
| **WLAN Interface Monitoring** | Tracks SSID, BSSID, RSSI, channel, authentication, cipher, and data rates |
| **Roaming Detection** | Identifies access point handoffs with handoff duration estimation |
| **Ping-Pong Detection** | Alerts on rapid successive roaming events (network instability) |
| **Latency Analysis** | Continuous PING to configurable targets with statistical analysis |
| **Throughput Sampling** | Measures network throughput and identifies throughput collapses |
| **DNS/HTTP Reachability** | Validates DNS resolution and HTTP connectivity to remote services |
| **Power Status Tracking** | Monitors device power state (battery, charger status) |
| **WLAN Event Log** | Integrates Windows WLAN AutoConfig event logs for root-cause analysis |
| **Interactive Dashboard** | Real-time Dash/Plotly web interface with historical views |
| **Batch Export** | Export data to CSV and JSON for external analysis |

## Architecture Overview

### System Architecture

```
┌───────────────────────────────────────────────────────────────────────────┐
│                      WLAN MONITORING ORCHESTRATOR                         │
│                                                                           │
│  ┌────────────────────────────────────────────────────────────────────┐  │
│  │                    TELEMETRY COLLECTION (Async)                    │  │
│  │                                                                    │  │
│  │  ┌─────────────────┐  ┌──────────────┐  ┌──────────────────┐     │  │
│  │  │ WLAN Interface  │  │ Ping Engine  │  │ Throughput       │     │  │
│  │  │ Snapshots       │  │ (netsh ICMP) │  │ Sampler          │     │  │
│  │  │ (every 3s)      │  │ (every 1s)   │  │ (every 2s)       │     │  │
│  │  └────────┬────────┘  └──────┬───────┘  └────────┬─────────┘     │  │
│  │           │                  │                   │                │  │
│  │  ┌────────┴───────────────────┴───────────────────┴────────┐     │  │
│  │  │ Optional Integrations:                                 │     │  │
│  │  │ • DNS/HTTP Reachability (every 12s)                   │     │  │
│  │  │ • Wi-Fi Network BSSID Snapshots (every 90s)           │     │  │
│  │  │ • WLAN Event Log Polling (every 15s)                  │     │  │
│  │  │ • Power Status (every 20s)                            │     │  │
│  │  └─────────────────────────────────────────────────────────┘     │  │
│  └────────────────────────────────────────────────────────────────────┘  │
│                                  │                                        │
│  ┌───────────────────────────────▼─────────────────────────────────────┐  │
│  │              ANALYTICS & ALERT ENGINE (Async Loop)                 │  │
│  │                                                                    │  │
│  │  ┌──────────────────┐  ┌──────────────┐  ┌──────────────────┐    │  │
│  │  │ Alert Evaluator  │  │ Roaming      │  │ Correlation      │    │  │
│  │  │ • RSSI analysis  │  │ Engine       │  │ Analyzer         │    │  │
│  │  │ • Latency spikes │  │ • Handoff    │  │ • Multi-metric   │    │  │
│  │  │ • Thruput check  │  │   detection  │  │   correlation    │    │  │
│  │  │ • Sticky client  │  │ • Ping-pong  │  │ • Summary stats  │    │  │
│  │  │   detection      │  │   flagging   │  │                  │    │  │
│  │  └──────────────────┘  └──────────────┘  └──────────────────┘    │  │
│  └────────────────────────────────────────────────────────────────────┘  │
│                                  │                                        │
│  ┌───────────────────────────────▼─────────────────────────────────────┐  │
│  │              DATA PERSISTENCE LAYER (SQLite)                       │  │
│  │                                                                    │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐       │  │
│  │  │ Wi-Fi Stats  │  │ Ping Samples │  │ Roaming Events   │       │  │
│  │  │              │  │              │  │                  │       │  │
│  │  │ • Snapshots  │  │ • Latencies  │  │ • Handoff info   │       │  │
│  │  │ • Signals    │  │ • Loss       │  │ • Ping-pong flag │       │  │
│  │  │ • Channels   │  │ • Statistics │  │ • Handoff dur.   │       │  │
│  │  └──────────────┘  └──────────────┘  └──────────────────┘       │  │
│  │                                                                    │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐       │  │
│  │  │ Throughput   │  │ Alerts       │  │ Reachability &   │       │  │
│  │  │ Samples      │  │              │  │ Power Status     │       │  │
│  │  │              │  │ • Type       │  │                  │       │  │
│  │  │ • Speed      │  │ • Severity   │  │ • DNS status     │       │  │
│  │  │ • Timestamp  │  │ • Metrics    │  │ • HTTP status    │       │  │
│  │  └──────────────┘  └──────────────┘  └──────────────────┘       │  │
│  └────────────────────────────────────────────────────────────────────┘  │
│                                  │                                        │
│  ┌───────────────────────────────▼─────────────────────────────────────┐  │
│  │         VISUALIZATION & EXPORT LAYER                               │  │
│  │                                                                    │  │
│  │  ┌─────────────────────────┐      ┌──────────────────────────┐   │  │
│  │  │  Interactive Dashboard  │      │  Batch Export (CSV/JSON) │   │  │
│  │  │  (Dash Web Interface)   │      │                          │   │  │
│  │  │                         │      │  • Historical data       │   │  │
│  │  │  • RSSI/Signal trends   │      │  • Roaming events        │   │  │
│  │  │  • Latency distribution │      │  • Alert summaries       │   │  │
│  │  │  • Roaming timeline     │      │  • Network stats         │   │  │
│  │  │  • Alert history        │      │                          │   │  │
│  │  │  • Live KPI metrics     │      │  • Customizable windows  │   │  │
│  │  └─────────────────────────┘      └──────────────────────────┘   │  │
│  └────────────────────────────────────────────────────────────────────┘  │
└───────────────────────────────────────────────────────────────────────────┘
```

### Data Flow Diagram

```
┌────────────────────────────────────┐
│   Windows WLAN Infrastructure      │
│   • netsh wlan commands            │
│   • WMI queries                    │
│   • Event logs                     │
│   • Power/battery status           │
└───────────────┬──────────────────┘
                │
                ▼
        ┌───────────────┐
        │  Collectors   │
        │  (Async)      │
        └───────┬───────┘
                │
        ┌───────┴──────────┬────────────┬────────────┐
        │                  │            │            │
        ▼                  ▼            ▼            ▼
    ┌────────┐        ┌────────┐  ┌────────┐  ┌────────┐
    │ WLAN   │        │ Ping   │  │Through-│  │ Events │
    │Snapshots│        │Samples │  │ put    │  │ & Power│
    └────┬───┘        └───┬────┘  └───┬────┘  └────┬───┘
         │                │           │           │
         └────────┬───────┴───────────┴───────────┘
                  │
                  ▼
    ┌─────────────────────────────┐
    │  Analytics & Alerts         │
    │  • Roaming detection        │
    │  • Anomaly detection        │
    │  • Correlation analysis     │
    └──────────────┬──────────────┘
                   │
                   ▼
    ┌─────────────────────────────┐
    │   SQLite Database           │
    │   (data/wifi_perf.sqlite3)  │
    └──────────────┬──────────────┘
                   │
        ┌──────────┴──────────┐
        │                     │
        ▼                     ▼
    ┌─────────────┐   ┌──────────────────┐
    │  Dashboard  │   │  Export (CSV/JSON)
    │  (Dash)     │   │  (Reports)       │
    └─────────────┘   └──────────────────┘
```

## Project Structure

```
.
├── main.py                      # Application entry point
├── orchestrator.py              # Core async monitoring orchestrator
├── config.yaml                  # Configuration (thresholds, intervals, targets)
├── requirements.txt             # Python dependencies
├── README.md                    # This file
│
├── telemetry/                   # Data collection modules
│   ├── __init__.py
│   ├── models.py               # Data models (WirelessInterfaceSnapshot, etc.)
│   ├── collector.py            # WLAN telemetry collector (netsh wrapper)
│   ├── parser.py               # netsh output parser
│   ├── wifi_snapshots.py       # Available networks & BSSID collection
│   ├── wlan_events.py          # Windows WLAN AutoConfig event log reader
│   ├── power_status.py         # Power/battery status collector
│   └── reachability.py         # DNS/HTTP reachability checks
│
├── analytics/                   # Analytics and alert generation
│   ├── __init__.py
│   ├── alerts.py               # Alert configuration and evaluator
│   ├── metrics.py              # Statistical metrics (ping stats, etc.)
│   ├── ping.py                 # Async PING sampler
│   ├── throughput.py           # Network throughput sampler
│   └── correlation.py          # Multi-metric correlation analysis
│
├── roaming/                     # Roaming detection engine
│   ├── __init__.py
│   └── engine.py               # Roaming event detection and ping-pong flagging
│
├── database/                    # Data persistence
│   ├── __init__.py
│   └── manager.py              # SQLite database manager (CRUD ops)
│
├── dashboard/                   # Web-based visualization
│   ├── __init__.py
│   └── app.py                  # Dash web application (real-time UI)
│
├── reports/                     # Data export and reporting
│   ├── __init__.py
│   └── exporter.py             # CSV/JSON export functionality
│
├── utils/                       # Utility modules
│   ├── __init__.py
│   ├── config.py               # YAML config loader and path resolver
│   ├── ist_time.py             # India Standard Time utilities
│   ├── logging_setup.py        # Logging configuration
│   └── network.py              # Network utilities (gateway detection, etc.)
│
├── data/                        # SQLite database (auto-created)
│   └── wifi_perf.sqlite3       # Performance metrics database
│
└── exports/                     # CSV/JSON exports (auto-created)
    └── *.csv/*.json            # Historical exports
```

## Key Features

### 1. **Real-Time Telemetry Collection**
- WLAN interface monitoring every 3 seconds
- Continuous PING sampling to multiple targets (default: 8.8.8.8, 1.1.1.1)
- Automatic gateway detection for primary ping target
- Optional throughput sampling
- Optional DNS/HTTP reachability checks

### 2. **Intelligent Roaming Detection**
- Detects Wi-Fi access point handoffs (BSSID changes)
- Calculates handoff duration based on RSSI and signal metrics
- **Ping-Pong Detection**: Flags rapid successive roaming events as network instability
- Stores all roaming events in database with detailed metrics

### 3. **Comprehensive Alerting System**
- **RSSI Alerts**: Weak (-70 dBm) and critical (-75 dBm) signal strength thresholds
- **Latency Spikes**: Detects sudden increases in ping latency (default: 150ms)
- **Packet Loss Detection**: Identifies sudden packet loss events
- **Throughput Analysis**: Flags throughput collapses (35% reduction)
- **Sticky Client Detection**: Identifies devices that don't roam despite poor signal
- **Throttled Alert Delivery**: Smart cooldowns to prevent alert fatigue

### 4. **Interactive Dash Dashboard**
- **RSSI & Signal Strength Charts**: Real-time and historical trends
- **Latency Distribution**: Boxplots and heatmaps of ping latencies
- **Roaming Timeline**: Visual representation of access point handoffs
- **Active Alerts**: Live alert feed with severity indicators
- **KPI Metrics**: Current SSID, BSSID, signal strength, channel info
- **Configurable Refresh**: Customizable dashboard update intervals
- **History Window**: Configurable time range (default: 120 minutes)

### 5. **Data Persistence & Export**
- **SQLite Database**: Structured storage of all metrics and events
- **CSV Export**: Historical data export for external analysis
- **JSON Export**: Summaries and correlations in JSON format
- **Batch Export**: Export data from configurable time windows (default: 24 hours)
- **Event-Based Storage**: Separate tables for WLAN stats, ping samples, roaming events, alerts

### 6. **Optional Integrations**
- **DNS/HTTP Reachability**: Validates connectivity to Google/Cloudflare DNS and Microsoft connectivity test
- **Wi-Fi Network Snapshots**: Captures available networks and BSSID information
- **WLAN Event Log**: Integrates with Windows WLAN AutoConfig event logs
- **Power Status Tracking**: Monitors device power state and charger status

## Installation

### Prerequisites

- **Windows 10 or Windows 11** (requires netsh WLAN commands)
- **Python 3.8 or higher**
- **pip** (Python package manager)
- **Administrator privileges** (for WLAN telemetry collection)

### Step-by-Step Installation

1. **Clone or Download the Repository**
   ```bash
   cd WLAN
   ```

2. **Create and Activate Virtual Environment (Recommended)**
   ```bash
   # Create virtual environment
   python -m venv .venv
   
   # Activate (Windows)
   .venv\Scripts\activate
   ```

3. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Verify Installation**
   ```bash
   python main.py --dashboard-only
   # Should start dashboard without errors
   ```

5. **Run Admin Check**
   ```bash
   # To collect WLAN telemetry, you need admin privileges
   # Right-click PowerShell and select "Run as administrator"
   python main.py
   ```

## Running the Monitor

### Full Monitoring Mode

Start the complete monitoring system with background telemetry collection and interactive dashboard:

```bash
python main.py
```

Then navigate to http://127.0.0.1:8050 in your browser.

**What Happens:**
- Background thread starts async telemetry collectors
- WLAN interface snapshots collected every 3 seconds
- Ping samples collected every 1 second
- Throughput samples collected every 2 seconds
- Analytics and alerts computed in parallel
- All data persisted to SQLite
- Dashboard updates in real-time

### Dashboard-Only Mode

View existing data without collecting new telemetry:

```bash
python main.py --dashboard-only
```

**Use Cases:**
- Analyzing historical data
- Running multiple dashboard instances
- Reducing system load during testing

### Export Data

Export collected data to CSV and JSON:

```bash
# Export last 24 hours (default)
python main.py --export

# Export last 72 hours
python main.py --export --hours 72

# Export last 1 week
python main.py --export --hours 168
```

**Exported Files:**
- `alerts_<timestamp>.csv` - All generated alerts
- `ping_samples_<timestamp>.csv` - PING latency samples
- `throughput_samples_<timestamp>.csv` - Throughput measurements
- `roaming_events_<timestamp>.csv` - Wi-Fi handoff events
- `wireless_samples_<timestamp>.csv` - WLAN interface snapshots
- `analytics_snapshots_<timestamp>.csv` - Correlation summaries
- `summary_<timestamp>.json` - Statistical summary

### Custom Configuration

Use a custom configuration file:

```bash
python main.py --config my_config.yaml
```

## Dashboard Features

### KPI Metrics Panel
- **Current SSID**: Connected network name
- **Current BSSID**: Access point MAC address
- **RSSI (dBm)**: Raw signal strength
- **Signal (%)**: Normalized signal percentage
- **Channel**: Wi-Fi channel number
- **Data Rates**: TX/RX transmission speeds
- **Avg Latency**: Mean PING latency
- **Packet Loss**: Current packet loss percentage

### Charts & Visualizations

1. **RSSI Over Time** - Real-time signal strength trends with critical thresholds
2. **Latency Distribution** - Boxplot of PING latencies with outlier detection
3. **Throughput History** - Network throughput over time
4. **Roaming Timeline** - Access point handoff events with durations
5. **Alert Activity** - Alert frequency and severity over time
6. **Correlation Heatmap** - Multi-metric correlations (optional)

### Interactive Controls
- **Time Range Selector**: View last 30min, 1hr, 2hrs, etc.
- **Metric Filter**: Toggle visibility of specific metrics
- **Export Button**: Quick export of visible chart data
- **Auto-Refresh**: Toggle real-time updates (default: every 3 seconds)

## Data Export & Analysis

### Export Format

**CSV Structure:**
```
timestamp,metric_name,value,unit,details
2026-05-13T10:30:45+05:30,rssi,-65,dBm,"BSSID: AA:BB:CC:DD:EE:FF"
2026-05-13T10:30:46+05:30,latency,28.5,ms,"Target: 8.8.8.8"
2026-05-13T10:30:47+05:30,roaming_event,45.2,ms,"From: AA:BB:CC:DD:EE:FF To: 11:22:33:44:55:66"
```

**JSON Summary:**
```json
{
  "export_timestamp": "2026-05-13T10:30:00+05:30",
  "period_hours": 24,
  "statistics": {
    "avg_rssi_dbm": -65.3,
    "min_rssi_dbm": -78.5,
    "max_rssi_dbm": -55.2,
    "avg_latency_ms": 32.1,
    "p99_latency_ms": 127.3,
    "packet_loss_percent": 0.8,
    "roaming_events": 12,
    "ping_pong_events": 2,
    "alert_count": 18
  }
}
```

### Using Exported Data

```python
import pandas as pd

# Load CSV
df = pd.read_csv("ping_samples_20260513_134526.csv")

# Analyze
print(df['latency'].describe())

# Plot
df['latency'].hist(bins=50)
```

## Configuration Guide

### config.yaml Structure

```yaml
telemetry:
  poll_interval_seconds: 3.0
  netsh_command: "netsh wlan show interfaces"

network:
  ping_interval_seconds: 1.0
  ping_timeout_seconds: 3.0
  ping_targets:
    - "8.8.8.8"
    - "1.1.1.1"
  gateway_ping: true

throughput:
  sample_interval_seconds: 2.0

alerts:
  # RSSI thresholds (dBm)
  rssi_weak_dbm: -70
  rssi_critical_dbm: -75
  
  # Performance thresholds
  latency_spike_ms: 150
  packet_loss_percent_spike: 5.0
  throughput_collapse_ratio: 0.35
  
  # Sticky client detection
  sticky_client_minutes: 5
  sticky_rssi_dbm: -75
  
  # Ping-pong roaming detection
  ping_pong_window_seconds: 45
  ping_pong_min_transitions: 3

roaming:
  min_samples_between_roams: 1

database:
  path: "data/wifi_perf.sqlite3"

dashboard:
  host: "127.0.0.1"
  port: 8050
  refresh_interval_ms: 3000
  history_minutes: 120

logging:
  level: "INFO"
  format: "%(asctime)s | %(levelname)s | %(name)s | %(message)s"

reports:
  output_dir: "exports"

integrations:
  reachability:
    enabled: true
    interval_seconds: 12.0
    dns_targets:
      - "google.com"
      - "cloudflare.com"
    http_targets:
      - "https://www.msftconnecttest.com/connecttest.txt"
    http_timeout_seconds: 10.0
  
  wifi_snapshots:
    enabled: true
    interval_seconds: 90.0
    run_networks_bssid: true
  
  wlan_event_log:
    enabled: true
    interval_seconds: 15.0
    log_name: "Microsoft-Windows-WLAN-AutoConfig/Operational"
    max_events_per_poll: 100
  
  power:
    enabled: true
    interval_seconds: 20.0
```

### Configuration Recommendations

**For Laptop User (Mobile Networks):**
```yaml
alerts:
  rssi_weak_dbm: -65
  ping_pong_window_seconds: 30
  ping_pong_min_transitions: 2
network:
  ping_targets:
    - "8.8.8.8"
    - "1.1.1.1"
    - "cloudflare.com"
```

**For Enterprise Network:**
```yaml
network:
  gateway_ping: true
integrations:
  wlan_event_log:
    enabled: true
    max_events_per_poll: 200
  reachability:
    enabled: true
    dns_targets:
      - "enterprise-dns.local"
```

**For Performance Testing:**
```yaml
telemetry:
  poll_interval_seconds: 1.0
throughput:
  sample_interval_seconds: 1.0
dashboard:
  refresh_interval_ms: 1000
```

## Alert Types & Thresholds

### RSSI/Signal Alerts

| Alert Type | Default | Severity | Action |
|-----------|---------|----------|--------|
| Weak Signal | -70 dBm | ⚠️ Warning | Monitor roaming readiness |
| Critical Signal | -75 dBm | 🔴 Critical | Expect potential disconnection |

### Latency Alerts

| Alert Type | Default | Severity | Cause |
|-----------|---------|----------|-------|
| Latency Spike | >150 ms | ⚠️ Warning | Network congestion or path degradation |
| High P99 Latency | >500 ms | 🔴 Critical | Severe network issues |

### Network Quality Alerts

| Alert Type | Default | Severity | Meaning |
|-----------|---------|----------|---------|
| Packet Loss | >5% | 🔴 Critical | Network packets being dropped |
| Throughput Collapse | >35% reduction | 🔴 Critical | Sudden throughput degradation |

### Roaming Alerts

| Alert Type | Condition | Severity | Meaning |
|-----------|-----------|----------|---------|
| Access Point Change | BSSID change | ℹ️ Info | Normal roaming event |
| Ping-Pong Roaming | 3+ transitions in 45s | 🔴 Critical | Device switching between APs rapidly |
| Sticky Client | No roam despite -75 dBm for 5min | ⚠️ Warning | Device not roaming when it should |

## Database Schema

### Tables

**wireless_samples**
- `ts` - Timestamp (ISO 8601, IST)
- `interface_name`, `description` - Interface identity
- `state`, `ssid`, `bssid` - Connection details
- `radio_type`, `authentication`, `cipher` - Security info
- `channel` - Wi-Fi channel
- `receive_rate_mbps`, `transmit_rate_mbps` - Data rates
- `signal_percent` - Signal strength (0-100%)
- `rssi_dbm` - Raw RSSI (dBm)

**ping_samples**
- `ts` - Timestamp
- `target` - Destination IP/hostname
- `success` - Boolean (1/0)
- `latency_ms` - Round-trip time

**roaming_events**
- `ts` - Timestamp
- `ssid` - Network name
- `prev_bssid`, `new_bssid` - Access point transition
- `rssi_before`, `rssi_after` - Signal change
- `handoff_ms` - Handoff duration estimate
- `ping_pong` - Rapid roaming flag
- `notes` - Additional context

**alerts**
- `ts` - Timestamp
- `alert_type` - Alert category
- `severity` - Critical/Warning/Info
- `message` - Alert description
- `metrics` - JSON of related measurements

**throughput_samples**
- `ts` - Timestamp
- `mbps` - Measured throughput
- `direction` - RX/TX

## Learning Outcomes

This project demonstrates several important networking and systems concepts:

### Windows Network Telemetry
- **netsh WLAN Commands**: Querying network interface configuration
- **WMI Integration**: Accessing system information via Windows Management Instrumentation
- **Event Log Parsing**: Reading Windows WLAN AutoConfig event logs
- **Power Status APIs**: Monitoring device power state

### Wireless Networking
- **Roaming Mechanics**: Understanding AP handoff detection and timing
- **RSSI & Signal Strength**: Interpreting Wi-Fi signal quality metrics
- **Channel Management**: Understanding Wi-Fi channel selection and bandwidth
- **Security Protocols**: Authentication and cipher suite selection

### Real-Time Monitoring
- **Async I/O**: Python asyncio for concurrent data collection
- **Threading Models**: Thread-safe data aggregation
- **Time-Series Databases**: SQLite schema design for metrics
- **Event Detection**: Algorithm design for anomaly detection

### Performance Analysis
- **Latency Measurement**: ICMP-based RTT calculation
- **Throughput Estimation**: Network speed measurement
- **Statistical Analysis**: Percentile analysis, outlier detection
- **Correlation Analysis**: Multi-metric relationship discovery

### Web Visualization
- **Real-Time Dashboards**: Dash/Plotly interactive UIs
- **Time-Series Charting**: Handling temporal data visualization
- **Alert Dashboarding**: User-friendly alert presentation
- **Data Filtering**: Interactive time-range and metric selection

### Software Architecture
- **Orchestration Patterns**: Coordinating async workflows
- **Configuration Management**: YAML-based configuration
- **Logging & Observability**: Structured logging for troubleshooting
- **Export Pipelines**: Data extraction and multi-format serialization

## Requirements

### Runtime
- Python 3.8 or higher
- Windows 10 or Windows 11
- Administrator privileges (for WLAN telemetry)

### Python Packages
- `dash>=2.14.0` - Web framework for dashboard
- `plotly>=5.18.0` - Interactive visualization
- `pandas>=2.0.0` - Data manipulation and analysis
- `numpy>=1.24.0` - Numerical computations
- `matplotlib>=3.7.0` - Static plotting (fallback)
- `psutil>=5.9.0` - System utilities
- `PyYAML>=6.0.0` - Configuration parsing

### System Requirements
- **Disk Space**: ~100 MB for virtual environment + SQLite database
- **Memory**: ~200 MB baseline, ~50 MB per hour of data retention
- **Network**: Connectivity to ping targets (8.8.8.8, 1.1.1.1 by default)

## License

This project is licensed under the MIT License - see [LICENSE](LICENSE) file for details.

## Acknowledgments

AirScope WLAN Analytics demonstrates intelligent network telemetry collection, real-time roaming detection, and comprehensive performance analysis for Windows environments. It serves as both an operational observability platform and an educational resource for understanding Wi-Fi networking, system monitoring, and real-time data visualization.

---

**For detailed implementation information and API documentation, refer to individual module docstrings and the project README files in subdirectories.**

**Key Modules to Explore:**
- `orchestrator.py` - Main async coordination logic
- `roaming/engine.py` - Roaming detection algorithm
- `analytics/alerts.py` - Alert generation system
- `dashboard/app.py` - Interactive visualization
- `database/manager.py` - Data persistence layer
   A i r S c o p e - W L A N - A n a l y t i c s - - I n t e l l i g e n t - W i - F i - R o a m i n g - N e t w o r k - P e r f o r m a n c e - O b s e r v a b i l i t y - P l a t f o r m 
 
 
