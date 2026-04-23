"""
Link Simulator - Parametric RTT simulation for IP pairs.

Uses fitted distributions (Gamma, Weibull, Lognormal, Normal) instead of KDE
for scalable, reproducible simulations.
"""

import json
import numpy as np
import scipy.stats as st
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional
from pathlib import Path


# Map distribution names to scipy.stats objects
DISTRIBUTIONS = {
    'normal': st.norm,
    'lognormal': st.lognorm,
    'gamma': st.gamma,
    'weibull': st.weibull_min,
}


@dataclass
class PathModel:
    """Model for a single network path."""
    label: str
    probability: float
    base_delay_ms: float


@dataclass
class DirectionModel:
    """Model for one direction (forward or reverse)."""
    jitter_distribution: str
    jitter_params: List[float]
    paths: List[PathModel]

    def get_distribution(self):
        """Get scipy distribution object with fitted parameters."""
        dist = DISTRIBUTIONS.get(self.jitter_distribution.lower())
        if dist is None:
            raise ValueError(f"Unknown distribution: {self.jitter_distribution}")
        return dist, self.jitter_params

    def sample_jitter(self, n: int) -> np.ndarray:
        """Sample n jitter values from the fitted distribution."""
        dist, params = self.get_distribution()
        return dist.rvs(*params, size=n)

    def sample_path_indices(self, n: int) -> np.ndarray:
        """Sample path indices according to probabilities."""
        probs = [p.probability for p in self.paths]
        return np.random.choice(len(self.paths), size=n, p=probs)

    def sample_rtt(self, n: int) -> np.ndarray:
        """Sample n RTT values."""
        # Choose paths
        path_indices = self.sample_path_indices(n)

        # Get base delays for chosen paths
        base_delays = np.array([self.paths[i].base_delay_ms for i in path_indices])

        # Sample jitter
        jitter = self.sample_jitter(n)

        # Clip negative jitter to 0
        jitter = np.maximum(jitter, 0)

        return base_delays + jitter


class LinkSimulator:
    """
    Simulator for an IP pair link using parametric distributions.

    Example usage:
        sim = LinkSimulator.load("models/01-12-toba.json")
        fwd_rtts = sim.sample_rtt("forward", n=100)
        rev_rtts = sim.sample_rtt("reverse", n=100)
    """

    def __init__(self, name: str, forward: DirectionModel, reverse: DirectionModel,
                 source_ip: str = "", dest_ip: str = ""):
        self.name = name
        self.source_ip = source_ip
        self.dest_ip = dest_ip
        self.forward = forward
        self.reverse = reverse

    def sample_rtt(self, direction: str, n: int = 1) -> np.ndarray:
        """
        Sample RTT values for a direction.

        Args:
            direction: "forward" or "reverse"
            n: number of samples

        Returns:
            numpy array of RTT values in milliseconds
        """
        if direction.lower() == "forward":
            return self.forward.sample_rtt(n)
        elif direction.lower() == "reverse":
            return self.reverse.sample_rtt(n)
        else:
            raise ValueError(f"Unknown direction: {direction}")

    def sample_burst(self, n_fwd: int, n_rev: int) -> Dict[str, np.ndarray]:
        """
        Simulate a measurement burst.

        Args:
            n_fwd: number of forward measurements
            n_rev: number of reverse measurements

        Returns:
            dict with "forward" and "reverse" RTT arrays
        """
        return {
            "forward": self.sample_rtt("forward", n_fwd),
            "reverse": self.sample_rtt("reverse", n_rev),
        }

    def save(self, path: str):
        """Save model to JSON file."""
        data = {
            "name": self.name,
            "source_ip": self.source_ip,
            "dest_ip": self.dest_ip,
            "forward": {
                "jitter_distribution": self.forward.jitter_distribution,
                "jitter_params": list(self.forward.jitter_params),
                "paths": [asdict(p) for p in self.forward.paths],
            },
            "reverse": {
                "jitter_distribution": self.reverse.jitter_distribution,
                "jitter_params": list(self.reverse.jitter_params),
                "paths": [asdict(p) for p in self.reverse.paths],
            },
        }

        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w') as f:
            json.dump(data, f, indent=2)

        print(f"Model saved to {path}")

    @classmethod
    def load(cls, path: str) -> "LinkSimulator":
        """Load model from JSON file."""
        with open(path, 'r') as f:
            data = json.load(f)

        forward = DirectionModel(
            jitter_distribution=data["forward"]["jitter_distribution"],
            jitter_params=data["forward"]["jitter_params"],
            paths=[PathModel(**p) for p in data["forward"]["paths"]],
        )

        reverse = DirectionModel(
            jitter_distribution=data["reverse"]["jitter_distribution"],
            jitter_params=data["reverse"]["jitter_params"],
            paths=[PathModel(**p) for p in data["reverse"]["paths"]],
        )

        return cls(
            name=data.get("name", "unnamed"),
            source_ip=data.get("source_ip", ""),
            dest_ip=data.get("dest_ip", ""),
            forward=forward,
            reverse=reverse,
        )

    @classmethod
    def from_fit_results(cls, name: str,
                         fwd_paths: List[Dict], fwd_jitter_dist: str, fwd_jitter_params: List[float],
                         rev_paths: List[Dict], rev_jitter_dist: str, rev_jitter_params: List[float],
                         source_ip: str = "", dest_ip: str = "") -> "LinkSimulator":
        """
        Create simulator from fitting results.

        Args:
            name: model name
            fwd_paths: list of dicts with keys: label, probability, base_delay_ms
            fwd_jitter_dist: distribution name for forward jitter
            fwd_jitter_params: fitted parameters for forward jitter
            rev_paths: list of dicts with keys: label, probability, base_delay_ms
            rev_jitter_dist: distribution name for reverse jitter
            rev_jitter_params: fitted parameters for reverse jitter
        """
        forward = DirectionModel(
            jitter_distribution=fwd_jitter_dist,
            jitter_params=list(fwd_jitter_params),
            paths=[PathModel(**p) for p in fwd_paths],
        )

        reverse = DirectionModel(
            jitter_distribution=rev_jitter_dist,
            jitter_params=list(rev_jitter_params),
            paths=[PathModel(**p) for p in rev_paths],
        )

        return cls(name=name, forward=forward, reverse=reverse,
                   source_ip=source_ip, dest_ip=dest_ip)

    def __repr__(self):
        return (f"LinkSimulator(name={self.name!r}, "
                f"fwd_paths={len(self.forward.paths)}, "
                f"rev_paths={len(self.reverse.paths)})")


if __name__ == "__main__":
    # Quick test
    print("LinkSimulator module loaded successfully")
    print(f"Available distributions: {list(DISTRIBUTIONS.keys())}")
