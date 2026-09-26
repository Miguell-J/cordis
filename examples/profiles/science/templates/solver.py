"""Approved example model and two fixed-step methods; no orchestration dependencies."""

from __future__ import annotations

import math


def rhs(x: float, v: float, omega: float) -> tuple[float, float]:
    return v, -(omega * omega) * x


def step(x: float, v: float, omega: float, dt: float, method: str) -> tuple[float, float]:
    if method == "velocity_verlet":
        acceleration = -(omega * omega) * x
        next_x = x + dt * v + 0.5 * dt * dt * acceleration
        next_v = v + 0.5 * dt * (acceleration - (omega * omega) * next_x)
        return next_x, next_v
    if method != "rk4":
        raise ValueError(f"Unsupported method: {method}")
    k1x, k1v = rhs(x, v, omega)
    k2x, k2v = rhs(x + dt * k1x / 2, v + dt * k1v / 2, omega)
    k3x, k3v = rhs(x + dt * k2x / 2, v + dt * k2v / 2, omega)
    k4x, k4v = rhs(x + dt * k3x, v + dt * k3v, omega)
    return (
        x + dt * (k1x + 2 * k2x + 2 * k3x + k4x) / 6,
        v + dt * (k1v + 2 * k2v + 2 * k3v + k4v) / 6,
    )


def trajectory(
    method: str, omega: float, dt: float, end: float, x0: float = 1.0, v0: float = 0.0
) -> list[tuple[float, float, float]]:
    count = round(end / dt)
    if not math.isclose(count * dt, end, abs_tol=1e-12):
        raise ValueError("The interval must be divisible by the fixed step")
    x, v = x0, v0
    result = [(0.0, x, v)]
    for index in range(1, count + 1):
        x, v = step(x, v, omega, dt, method)
        result.append((index * dt, x, v))
    return result


def analytic(t: float, omega: float, x0: float, v0: float) -> tuple[float, float]:
    cosine, sine = math.cos(omega * t), math.sin(omega * t)
    return x0 * cosine + v0 * sine / omega, v0 * cosine - omega * x0 * sine
