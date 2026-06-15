# HANA Partitioning Advisor

An AI agent that connects to SAP HANA instances to detect partitioning candidates, recommend optimal strategies, identify partition skew, generate human-review DDL, and issue pre-breach alerts with time-to-breach projections.

## Overview

Uses A2A Protocol, LangGraph, LiteLLM, and SAP Cloud SDK.

## Structure

- `app/main.py` - A2A server entry
- `app/agent_executor.py` - Request handling
- `app/agent.py` - Agent logic
