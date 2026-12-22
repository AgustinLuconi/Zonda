"""Caso de uso: planificar las rutas de un día de reparto."""

from __future__ import annotations

from zonda.application.evaluation import Assignment, evaluate_routes
from zonda.domain.indexing import problem_locations
from zonda.domain.models import Plan, RoutingProblem
from zonda.domain.ports import RouteOptimizer, TravelMatrixProvider


class PlanRoutes:
    def __init__(self, matrix_provider: TravelMatrixProvider, optimizer: RouteOptimizer) -> None:
        self._matrix_provider = matrix_provider
        self._optimizer = optimizer

    def execute(self, problem: RoutingProblem) -> Plan:
        if not problem.shipments or not problem.vehicles:
            return Plan(
                routes=(),
                unassigned=tuple(s.id for s in problem.shipments),
                engine=self._optimizer.name,
            )
        matrix = self._matrix_provider.matrix(problem_locations(problem))
        return self._optimizer.optimize(problem, matrix)

    def evaluate(self, problem: RoutingProblem, assignment: Assignment) -> Plan:
        """Recalcula rutas con el orden que se le pasa, sin optimizar."""
        if not problem.shipments or not problem.vehicles:
            return Plan(
                routes=(), unassigned=tuple(s.id for s in problem.shipments), engine="manual"
            )
        matrix = self._matrix_provider.matrix(problem_locations(problem))
        return evaluate_routes(problem, matrix, assignment, engine="manual")
