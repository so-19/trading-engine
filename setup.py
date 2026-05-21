from setuptools import setup, find_packages
setup(
    name="trading-orderbook",
    version="1.0.0",
    description="High-performance L3 order book with event-driven matching engine",
    packages=find_packages(exclude=["tests*", "examples*", "benchmarks*"]),
    install_requires=["sortedcontainers>=2.4.0"],
    python_requires=">=3.9",
)
