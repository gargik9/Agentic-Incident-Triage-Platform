package com.triage.alert;

public enum IncidentStatus {
    /** Alert received, nobody has looked at it yet. */
    OPEN,
    /** The agent is investigating. */
    INVESTIGATING,
    /** The agent has written a root-cause summary. */
    TRIAGED,
    /** The underlying problem is fixed. */
    RESOLVED
}
