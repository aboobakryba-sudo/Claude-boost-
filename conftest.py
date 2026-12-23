from collections.abc import Iterator
from typing import Any

import pytest
from opentelemetry.metrics import _internal as metrics_internal
from opentelemetry.metrics import set_meter_provider
from opentelemetry.sdk.metrics import Counter, Histogram, MeterProvider, UpDownCounter
from opentelemetry.sdk.metrics.export import AggregationTemporality, InMemoryMetricReader
from opentelemetry.util._once import Once

_SESSION_READER: InMemoryMetricReader | None = None
_SESSION_PROVIDER: MeterProvider | None = None


def pytest_configure(config: pytest.Config) -> None:
    global _SESSION_READER, _SESSION_PROVIDER
    metrics_internal._METER_PROVIDER = None
    metrics_internal._METER_PROVIDER_SET_ONCE = Once()
    _SESSION_READER = InMemoryMetricReader(
        preferred_temporality={
            Counter: AggregationTemporality.DELTA,
            UpDownCounter: AggregationTemporality.DELTA,
            Histogram: AggregationTemporality.DELTA,
        }
    )
    _SESSION_PROVIDER = MeterProvider(metric_readers=[_SESSION_READER])
    set_meter_provider(_SESSION_PROVIDER)


def pytest_unconfigure(config: pytest.Config) -> None:
    global _SESSION_READER, _SESSION_PROVIDER
    if _SESSION_PROVIDER is not None:
        _SESSION_PROVIDER.shutdown()
    _SESSION_READER = None
    _SESSION_PROVIDER = None


class _MetricReader:
    def __init__(self, reader: InMemoryMetricReader) -> None:
        self._reader = reader

    def _matching_points(self, name: str, attributes: dict[str, Any] | None) -> list[Any]:
        points: list[Any] = []
        data = self._reader.get_metrics_data()
        if data is None:
            return points
        for resource in data.resource_metrics:
            for scope in resource.scope_metrics:
                for metric in scope.metrics:
                    if metric.name != name:
                        continue
                    for point in metric.data.data_points:
                        if attributes is None or all(point.attributes.get(key) == value for key, value in attributes.items()):
                            points.append(point)
        return points

    def points(self, name: str, attributes: dict[str, Any] | None = None) -> list[Any]:
        return self._matching_points(name, attributes)

    def total(self, name: str, attributes: dict[str, Any] | None = None) -> float:
        total = 0.0
        for point in self._matching_points(name, attributes):
            if hasattr(point, "value"):
                total += point.value
            elif hasattr(point, "count"):
                total += point.count
        return total


@pytest.fixture
def metric_reader() -> Iterator[_MetricReader]:
    assert _SESSION_READER is not None
    _SESSION_READER.get_metrics_data()
    yield _MetricReader(_SESSION_READER)
    _SESSION_READER.get_metrics_data()
