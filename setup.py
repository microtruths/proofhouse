"""Supplies the one field pyproject.toml leaves to it: the licence.

Everything else about the package is in pyproject.toml. The licence is here
because the only form of `project.license` that new setuptools accepts
without a deprecation warning cannot be read by the setuptools that Python
3.7 and 3.8 can install.
"""
from setuptools import setup

setup(license="Apache-2.0")
