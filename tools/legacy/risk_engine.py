import numpy as np


class RiskEngine:

    def __init__(
        self,
        mahalanobis_weight=0.5,
        isolation_forest_weight=0.5,
        mahalanobis_scale=13.02,
        isolation_forest_scale=0.0058
    ):
        """
        Risk Engine for combining Mahalanobis and
        Isolation Forest anomaly scores.

        The engine returns a normalized risk score in [0, 1].

        Higher risk = typing behavior is more anomalous.
        """

        total_weight = (
            mahalanobis_weight
            + isolation_forest_weight
        )

        if total_weight <= 0:
            raise ValueError(
                "Model weights must sum to a positive value."
            )

        self.mahalanobis_weight = (
            mahalanobis_weight / total_weight
        )

        self.isolation_forest_weight = (
            isolation_forest_weight / total_weight
        )

        # Observed approximate Mahalanobis EER point
        # from calibration.
        self.mahalanobis_scale = mahalanobis_scale

        # Observed approximate IF EER point.
        self.isolation_forest_scale = isolation_forest_scale

    # --------------------------------------------------
    # MAHALANOBIS
    # --------------------------------------------------

    def normalize_mahalanobis(self, score):
        """
        Mahalanobis:
            higher distance = more anomalous

        Maps the score to approximately [0, 1].
        """

        score = float(score)

        if score <= 0:
            return 0.0

        risk = score / self.mahalanobis_scale

        return float(
            np.clip(risk, 0.0, 1.0)
        )

    # --------------------------------------------------
    # ISOLATION FOREST
    # --------------------------------------------------

    def normalize_isolation_forest(self, score):
        """
        Isolation Forest decision_function:

            higher score = more normal
            lower score  = more anomalous

        Therefore we invert the score.

        The observed calibration EER point was
        approximately 0.0058.
        """

        score = float(score)

        # Convert IF score into anomaly risk.

        # Values above the reference point are treated
        # as increasingly normal.
        if score >= self.isolation_forest_scale:
            risk = 0.0
        else:
            # Map the negative side toward 1.
            #
            # -0.1 → high risk
            #  0.0058 → low risk
            #
            risk = (
                self.isolation_forest_scale - score
            ) / (
                self.isolation_forest_scale + 0.1
            )

        return float(
            np.clip(risk, 0.0, 1.0)
        )

    # --------------------------------------------------
    # ENSEMBLE
    # --------------------------------------------------

    def calculate_risk(
        self,
        mahalanobis_score,
        isolation_forest_score
    ):
        """
        Combine both anomaly detectors.

        Returns:
            dict containing individual risks,
            ensemble risk and suggested risk level.
        """

        mahalanobis_risk = (
            self.normalize_mahalanobis(
                mahalanobis_score
            )
        )

        isolation_forest_risk = (
            self.normalize_isolation_forest(
                isolation_forest_score
            )
        )

        ensemble_risk = (
            self.mahalanobis_weight
            * mahalanobis_risk
            +
            self.isolation_forest_weight
            * isolation_forest_risk
        )

        risk_level = self.get_risk_level(
            ensemble_risk
        )

        return {
            "mahalanobis_score": float(
                mahalanobis_score
            ),

            "mahalanobis_risk": mahalanobis_risk,

            "isolation_forest_score": float(
                isolation_forest_score
            ),

            "isolation_forest_risk":
                isolation_forest_risk,

            "risk_score": float(
                np.clip(ensemble_risk, 0.0, 1.0)
            ),

            "risk_level": risk_level
        }

    # --------------------------------------------------
    # RISK LEVEL
    # --------------------------------------------------

    def get_risk_level(self, risk_score):
        """
        Converts risk score into a descriptive level.

        These are SDK defaults for demonstration.
        The host application can apply its own policy.
        """

        if risk_score < 0.35:
            return "low"

        elif risk_score < 0.70:
            return "medium"

        else:
            return "high"