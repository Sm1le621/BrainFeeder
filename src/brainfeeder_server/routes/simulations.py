"""The user's own simulations (packages of text files with a version history)."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter

from brainfeeder.services import user_sims
from brainfeeder_server.deps import CurrentUser
from brainfeeder_server.schemas import (
    SimulationIn,
    SimulationOut,
    SimulationPackageOut,
    SimulationVersionOut,
)

router = APIRouter(prefix="/simulations", tags=["simulations"])


def _out(info: user_sims.SimulationInfo) -> SimulationOut:
    return SimulationOut(**asdict(info))


@router.get("", response_model=list[SimulationOut])
def list_simulations(user: CurrentUser) -> list[SimulationOut]:
    return [_out(i) for i in user_sims.list_simulations(user.id)]


@router.post("", response_model=SimulationOut, status_code=201)
def create_simulation(body: SimulationIn, user: CurrentUser) -> SimulationOut:
    return _out(user_sims.create_simulation(user.id, body.files, body.checks_passed, body.checks_total))


@router.put("/{sim_id}", response_model=SimulationOut)
def update_simulation(sim_id: int, body: SimulationIn, user: CurrentUser) -> SimulationOut:
    """Save a new version."""
    return _out(user_sims.update_simulation(user.id, sim_id, body.files, body.checks_passed, body.checks_total))


@router.get("/{sim_id}/package", response_model=SimulationPackageOut)
def get_package(sim_id: int, user: CurrentUser, version: int | None = None) -> SimulationPackageOut:
    return SimulationPackageOut(files=user_sims.get_package(user.id, sim_id, version))


@router.get("/{sim_id}/versions", response_model=list[SimulationVersionOut])
def list_versions(sim_id: int, user: CurrentUser) -> list[SimulationVersionOut]:
    return [SimulationVersionOut(**asdict(v)) for v in user_sims.list_versions(user.id, sim_id)]


@router.post("/{sim_id}/versions/{number}/restore", response_model=SimulationOut)
def restore_version(sim_id: int, number: int, user: CurrentUser) -> SimulationOut:
    """Make an old version current again (as a new version)."""
    return _out(user_sims.restore_version(user.id, sim_id, number))


@router.delete("/{sim_id}", status_code=204)
def delete_simulation(sim_id: int, user: CurrentUser) -> None:
    user_sims.delete_simulation(user.id, sim_id)
