import csv
import numpy as np

from listener import Listener
from features import FeatureExtractor
from mahalanobis import MahalanobisDetector
from isolationforest import IsolationForestDetector


# ============================================================
# CONFIGURATION
# ============================================================

USER_ID = "test_user_009"

PASSWORD_LENGTH = 4

GENUINE_SAMPLES = 30
IMPOSTOR_SAMPLES = 30

OUTPUT_FILE = "calibration_results_v2.csv"


# ============================================================
# SAMPLE COLLECTION
# ============================================================

def collect_sample():

    listener = Listener()

    print("\n----------------------------------------")
    print(f"Type the {PASSWORD_LENGTH}-digit PIN.")
    print("Press Enter when finished.")
    print("----------------------------------------")

    raw_data = listener.start()

    extractor = FeatureExtractor()

    result = extractor.extract(raw_data)

    if result["vector"] is None:

        print(
            "Invalid sample:",
            result["reason"]
        )

        return None

    vector = np.asarray(
        result["vector"],
        dtype=float
    )

    return vector


# ============================================================
# GENUINE COLLECTION
# ============================================================

def collect_genuine():

    print("\n========================================")
    print("       GENUINE SAMPLE COLLECTION")
    print("========================================")

    print(
        f"\nYou will type your PIN "
        f"{GENUINE_SAMPLES} times."
    )

    input(
        "\nPress Enter when you are ready..."
    )

    samples = []

    while len(samples) < GENUINE_SAMPLES:

        number = len(samples) + 1

        print("\n----------------------------------------")
        print(
            f"GENUINE SAMPLE "
            f"{number}/{GENUINE_SAMPLES}"
        )
        print("----------------------------------------")

        vector = collect_sample()

        if vector is None:
            print("Sample discarded.")
            continue

        samples.append(vector)

        print("✓ Genuine sample recorded.")

    return samples


# ============================================================
# IMPOSTOR COLLECTION
# ============================================================

def collect_impostor():

    print("\n========================================")
    print("       IMPOSTOR SAMPLE COLLECTION")
    print("========================================")

    print(
        f"\nThe other person will type the SAME PIN "
        f"{IMPOSTOR_SAMPLES} times."
    )

    print(
        "\nIMPORTANT:"
        "\n- Use the same PIN."
        "\n- Do not tell Sekeyure which samples are impostor."
        "\n- These samples are NOT stored as trusted."
    )

    input(
        "\nPress Enter when the impostor is ready..."
    )

    samples = []

    while len(samples) < IMPOSTOR_SAMPLES:

        number = len(samples) + 1

        print("\n----------------------------------------")
        print(
            f"IMPOSTOR SAMPLE "
            f"{number}/{IMPOSTOR_SAMPLES}"
        )
        print("----------------------------------------")

        vector = collect_sample()

        if vector is None:
            print("Sample discarded.")
            continue

        samples.append(vector)

        print("✓ Impostor sample recorded.")

    return samples


# ============================================================
# MODEL SCORING
# ============================================================

def score_samples(
    mahalanobis,
    isolation_forest,
    samples
):

    mahalanobis_scores = []
    isolation_forest_scores = []

    for vector in samples:

        mahalanobis_scores.append(
            mahalanobis.score(vector)
        )

        isolation_forest_scores.append(
            isolation_forest.score(vector)
        )

    return (
        np.asarray(mahalanobis_scores),
        np.asarray(isolation_forest_scores)
    )


# ============================================================
# EMPIRICAL NORMALIZATION
# ============================================================

class ScoreNormalizer:

    """
    Converts raw model scores into a common
    anomaly-risk scale [0, 1].

    0 = very normal
    1 = very anomalous
    """

    def __init__(self):

        self.genuine_sorted = None

    def fit(self, genuine_scores):

        genuine_scores = np.asarray(
            genuine_scores,
            dtype=float
        )

        self.genuine_sorted = np.sort(
            genuine_scores
        )

    def transform(self, scores):

        if self.genuine_sorted is None:

            raise ValueError(
                "Normalizer has not been fitted."
            )

        scores = np.asarray(
            scores,
            dtype=float
        )

        normalized = []

        n = len(self.genuine_sorted)

        for score in scores:

            # Empirical percentile:
            #
            # What fraction of genuine scores
            # are <= this score?
            #
            # Higher percentile = more anomalous
            #
            rank = np.searchsorted(
                self.genuine_sorted,
                score,
                side="right"
            )

            percentile = rank / n

            normalized.append(
                percentile
            )

        return np.asarray(normalized)


class InvertedScoreNormalizer:

    """
    For models where LOWER raw score means
    MORE anomalous.

    Example:
        Isolation Forest

    Converts:

        high score → low risk
        low score  → high risk
    """

    def __init__(self):

        self.genuine_sorted = None

    def fit(self, genuine_scores):

        genuine_scores = np.asarray(
            genuine_scores,
            dtype=float
        )

        self.genuine_sorted = np.sort(
            genuine_scores
        )

    def transform(self, scores):

        if self.genuine_sorted is None:

            raise ValueError(
                "Normalizer has not been fitted."
            )

        scores = np.asarray(
            scores,
            dtype=float
        )

        normalized = []

        n = len(self.genuine_sorted)

        for score in scores:

            rank = np.searchsorted(
                self.genuine_sorted,
                score,
                side="left"
            )

            percentile = rank / n

            # Invert direction
            risk = 1.0 - percentile

            normalized.append(
                risk
            )

        return np.asarray(normalized)


# ============================================================
# THRESHOLD EVALUATION
# ============================================================

def evaluate_thresholds(
    genuine_scores,
    impostor_scores,
    higher_is_risk=True
):

    all_scores = np.concatenate([
        genuine_scores,
        impostor_scores
    ])

    thresholds = np.linspace(
        np.min(all_scores),
        np.max(all_scores),
        1000
    )

    results = []

    for threshold in thresholds:

        if higher_is_risk:

            genuine_rejected = np.sum(
                genuine_scores > threshold
            )

            impostor_accepted = np.sum(
                impostor_scores <= threshold
            )

        else:

            genuine_rejected = np.sum(
                genuine_scores < threshold
            )

            impostor_accepted = np.sum(
                impostor_scores >= threshold
            )

        frr = (
            genuine_rejected /
            len(genuine_scores)
        )

        far = (
            impostor_accepted /
            len(impostor_scores)
        )

        results.append({
            "threshold": threshold,
            "far": far,
            "frr": frr
        })

    return results


# ============================================================
# EER
# ============================================================

def find_eer(results):

    return min(
        results,
        key=lambda row:
        abs(row["far"] - row["frr"])
    )


# ============================================================
# AUC
# ============================================================

def calculate_auc(
    genuine_scores,
    impostor_scores
):

    """
    Calculates AUC using the probability that
    a randomly selected impostor has a higher
    anomaly score than a randomly selected genuine.

    Assumes HIGHER = more anomalous.
    """

    genuine_scores = np.asarray(
        genuine_scores
    )

    impostor_scores = np.asarray(
        impostor_scores
    )

    wins = 0.0
    total = (
        len(genuine_scores) *
        len(impostor_scores)
    )

    for impostor in impostor_scores:

        wins += np.sum(
            impostor > genuine_scores
        )

        wins += 0.5 * np.sum(
            impostor == genuine_scores
        )

    return wins / total


# ============================================================
# SECURITY OPERATING POINT
# ============================================================

def find_threshold_at_far(
    results,
    target_far
):

    valid = [
        row
        for row in results
        if row["far"] <= target_far
    ]

    if not valid:
        return None

    return min(
        valid,
        key=lambda row: row["frr"]
    )


# ============================================================
# PRINT DISTRIBUTION
# ============================================================

def print_distribution(
    name,
    genuine,
    impostor
):

    print("\n----------------------------------------")
    print(name)
    print("----------------------------------------")

    print(
        f"Genuine:"
        f"  mean={np.mean(genuine):.4f}"
        f"  median={np.median(genuine):.4f}"
        f"  std={np.std(genuine):.4f}"
    )

    print(
        f"Impostor:"
        f" mean={np.mean(impostor):.4f}"
        f"  median={np.median(impostor):.4f}"
        f"  std={np.std(impostor):.4f}"
    )

    print(
        f"Min/Max Genuine:"
        f" {np.min(genuine):.4f}"
        f" / {np.max(genuine):.4f}"
    )

    print(
        f"Min/Max Impostor:"
        f" {np.min(impostor):.4f}"
        f" / {np.max(impostor):.4f}"
    )


# ============================================================
# PRINT CALIBRATION RESULTS
# ============================================================

def print_calibration_results(
    model_name,
    genuine,
    impostor,
    results
):

    eer = find_eer(results)

    auc = calculate_auc(
        genuine,
        impostor
    )

    print("\n========================================")
    print(f"       {model_name}")
    print("========================================")

    print_distribution(
        model_name,
        genuine,
        impostor
    )

    print("\nPerformance:")
    print(
        f"AUC : {auc:.4f}"
    )

    print("\nEER operating point:")

    print(
        f"Threshold : "
        f"{eer['threshold']:.6f}"
    )

    print(
        f"FAR       : "
        f"{eer['far'] * 100:.2f}%"
    )

    print(
        f"FRR       : "
        f"{eer['frr'] * 100:.2f}%"
    )

    print("\nSecurity operating points:")

    for target_far in [
        0.10,
        0.05,
        0.01
    ]:

        result = find_threshold_at_far(
            results,
            target_far
        )

        if result is None:

            print(
                f"FAR <= {target_far * 100:.0f}%"
                f" : unavailable"
            )

        else:

            print(
                f"FAR <= {target_far * 100:.0f}%"
                f" : threshold="
                f"{result['threshold']:.6f}"
                f", FRR="
                f"{result['frr'] * 100:.2f}%"
            )


# ============================================================
# SAVE RAW + NORMALIZED RESULTS
# ============================================================

def save_results(
    genuine_mahalanobis,
    genuine_if,
    impostor_mahalanobis,
    impostor_if,
    genuine_m_risk,
    genuine_if_risk,
    impostor_m_risk,
    impostor_if_risk,
    genuine_ensemble,
    impostor_ensemble
):

    with open(
        OUTPUT_FILE,
        "w",
        newline=""
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "sample_type",
            "sample_number",

            "mahalanobis",
            "mahalanobis_risk",

            "isolation_forest",
            "isolation_forest_risk",

            "ensemble_risk"
        ])

        for i in range(
            len(genuine_mahalanobis)
        ):

            writer.writerow([
                "genuine",
                i + 1,

                genuine_mahalanobis[i],
                genuine_m_risk[i],

                genuine_if[i],
                genuine_if_risk[i],

                genuine_ensemble[i]
            ])

        for i in range(
            len(impostor_mahalanobis)
        ):

            writer.writerow([
                "impostor",
                i + 1,

                impostor_mahalanobis[i],
                impostor_m_risk[i],

                impostor_if[i],
                impostor_if_risk[i],

                impostor_ensemble[i]
            ])

    print(
        f"\nCalibration data saved to "
        f"{OUTPUT_FILE}"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    print("\n========================================")
    print("       SEKEYURE CALIBRATION V2")
    print("========================================")

    print(
        "\nUser:",
        USER_ID
    )

    # --------------------------------------------------------
    # LOAD MODELS
    # --------------------------------------------------------

    print("\nLoading models...")

    mahalanobis = MahalanobisDetector(
        USER_ID
    )

    mahalanobis.load_profile()

    isolation_forest = IsolationForestDetector(
        USER_ID
    )

    if not isolation_forest.load():

        raise ValueError(
            "Isolation Forest model not found."
        )

    print("✓ Mahalanobis loaded")
    print("✓ Isolation Forest loaded")

    # --------------------------------------------------------
    # COLLECT DATA
    # --------------------------------------------------------

    genuine_samples = collect_genuine()

    impostor_samples = collect_impostor()

    # --------------------------------------------------------
    # SCORE DATA
    # --------------------------------------------------------

    print("\nScoring genuine samples...")

    (
        genuine_mahalanobis,
        genuine_if
    ) = score_samples(
        mahalanobis,
        isolation_forest,
        genuine_samples
    )

    print("✓ Genuine scores calculated")

    print("\nScoring impostor samples...")

    (
        impostor_mahalanobis,
        impostor_if
    ) = score_samples(
        mahalanobis,
        isolation_forest,
        impostor_samples
    )

    print("✓ Impostor scores calculated")

    # ========================================================
    # RAW MODEL EVALUATION
    # ========================================================

    # --------------------------------------------------------
    # Mahalanobis
    # --------------------------------------------------------

    mahalanobis_results = evaluate_thresholds(
        genuine_mahalanobis,
        impostor_mahalanobis,
        higher_is_risk=True
    )

    print_calibration_results(
        "MAHALANOBIS",
        genuine_mahalanobis,
        impostor_mahalanobis,
        mahalanobis_results
    )

    # --------------------------------------------------------
    # Isolation Forest
    # --------------------------------------------------------

    if_results = evaluate_thresholds(
        genuine_if,
        impostor_if,
        higher_is_risk=False
    )

    print_calibration_results(
        "ISOLATION FOREST",
        genuine_if,
        impostor_if,
        if_results
    )

    # ========================================================
    # NORMALIZATION
    # ========================================================

    print("\n========================================")
    print("       SCORE NORMALIZATION")
    print("========================================")

    # Mahalanobis:
    # HIGHER = more anomalous

    mahalanobis_normalizer = (
        ScoreNormalizer()
    )

    mahalanobis_normalizer.fit(
        genuine_mahalanobis
    )

    genuine_m_risk = (
        mahalanobis_normalizer.transform(
            genuine_mahalanobis
        )
    )

    impostor_m_risk = (
        mahalanobis_normalizer.transform(
            impostor_mahalanobis
        )
    )

    # Isolation Forest:
    # LOWER = more anomalous

    if_normalizer = (
        InvertedScoreNormalizer()
    )

    if_normalizer.fit(
        genuine_if
    )

    genuine_if_risk = (
        if_normalizer.transform(
            genuine_if
        )
    )

    impostor_if_risk = (
        if_normalizer.transform(
            impostor_if
        )
    )

    print(
        "✓ Mahalanobis normalized"
    )

    print(
        "✓ Isolation Forest normalized"
    )

    # ========================================================
    # ENSEMBLE
    # ========================================================

    print("\n========================================")
    print("       ENSEMBLE CALIBRATION")
    print("========================================")

    # V2 starting point.
    #
    # We are NOT claiming these are optimal.
    # We will tune them using validation data.

    MAHALANOBIS_WEIGHT = 0.5
    ISOLATION_FOREST_WEIGHT = 0.5

    genuine_ensemble = (
        MAHALANOBIS_WEIGHT *
        genuine_m_risk
        +
        ISOLATION_FOREST_WEIGHT *
        genuine_if_risk
    )

    impostor_ensemble = (
        MAHALANOBIS_WEIGHT *
        impostor_m_risk
        +
        ISOLATION_FOREST_WEIGHT *
        impostor_if_risk
    )

    print(
        "\nEnsemble weights:"
    )

    print(
        f"Mahalanobis       : "
        f"{MAHALANOBIS_WEIGHT}"
    )

    print(
        f"Isolation Forest  : "
        f"{ISOLATION_FOREST_WEIGHT}"
    )

    # --------------------------------------------------------
    # Evaluate ensemble
    # --------------------------------------------------------

    ensemble_results = evaluate_thresholds(
        genuine_ensemble,
        impostor_ensemble,
        higher_is_risk=True
    )

    print_calibration_results(
        "ENSEMBLE RISK SCORE",
        genuine_ensemble,
        impostor_ensemble,
        ensemble_results
    )

    # ========================================================
    # SHOW SAMPLE NORMALIZED SCORES
    # ========================================================

    print("\n========================================")
    print("       NORMALIZED SCORE EXAMPLES")
    print("========================================")

    print(
        "\nFirst 5 genuine samples:"
    )

    for i in range(
        min(5, len(genuine_ensemble))
    ):

        print(
            f"G{i + 1}: "
            f"M-risk={genuine_m_risk[i]:.3f}, "
            f"IF-risk={genuine_if_risk[i]:.3f}, "
            f"ensemble={genuine_ensemble[i]:.3f}"
        )

    print(
        "\nFirst 5 impostor samples:"
    )

    for i in range(
        min(5, len(impostor_ensemble))
    ):

        print(
            f"I{i + 1}: "
            f"M-risk={impostor_m_risk[i]:.3f}, "
            f"IF-risk={impostor_if_risk[i]:.3f}, "
            f"ensemble={impostor_ensemble[i]:.3f}"
        )

    # ========================================================
    # SAVE
    # ========================================================

    save_results(
        genuine_mahalanobis,
        genuine_if,
        impostor_mahalanobis,
        impostor_if,

        genuine_m_risk,
        genuine_if_risk,

        impostor_m_risk,
        impostor_if_risk,

        genuine_ensemble,
        impostor_ensemble
    )

    # ========================================================
    # COMPLETE
    # ========================================================

    print("\n========================================")
    print("       CALIBRATION V2 COMPLETE")
    print("========================================")

    print(
        "\nThe ensemble risk score is now in [0, 1]."
    )

    print(
        "Higher score = greater behavioral anomaly."
    )

    print(
        "\nDo NOT hardcode the EER threshold yet."
    )

    print(
        "Use the FAR/FRR operating point appropriate "
        "for the host application's security requirements."
    )


if __name__ == "__main__":
    main()