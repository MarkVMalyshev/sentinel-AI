"""Deterministic behavioral engine.

Pipeline: events -> windowed signals -> state classification -> trajectory
-> intervention decision. No LLM anywhere in this package; every output
carries the evidence that produced it.
"""
