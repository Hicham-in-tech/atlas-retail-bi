"""Exception hierarchy. Catch the narrowest type you can; never use a bare ``except``."""

from __future__ import annotations


class RetailBIError(Exception):
    """Base class for every error raised by this package."""


# --- configuration -----------------------------------------------------------------------------
class ConfigError(RetailBIError):
    """Configuration file is missing, malformed or holds an invalid value."""


# --- extraction --------------------------------------------------------------------------------
class ExtractionError(RetailBIError):
    """A source could not be extracted."""


class SourceMissingError(ExtractionError):
    """The source file or endpoint does not exist."""


class SourceSchemaError(ExtractionError):
    """The source is readable but required columns are missing or it cannot be parsed."""


class TransientSourceError(ExtractionError):
    """Temporary failure (network, timeout, 5xx). The only error that may be retried."""


class SnapshotExistsError(ExtractionError):
    """A raw snapshot already exists for this run and source; raw data is immutable."""


# --- validation --------------------------------------------------------------------------------
class ValidationError(RetailBIError):
    """Data failed a validation rule."""


class CriticalQualityError(ValidationError):
    """A CRITICAL quality-gate finding: publication must not happen."""


# --- publication -------------------------------------------------------------------------------
class PublicationError(RetailBIError):
    """The warehouse snapshot could not be built, checked or published."""


class LockBusyError(PublicationError):
    """Another writer holds the warehouse lock."""
