"""Versioned application routes, served through the signed-in app gateway."""

from fastapi import params

dependencies: tuple[params.Depends, ...] = ()
