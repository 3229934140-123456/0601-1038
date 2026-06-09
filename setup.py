from setuptools import setup, find_packages

setup(
    name="csv_validator",
    version="1.0.0",
    description="水路运输集装箱配载校验命令行工具",
    packages=find_packages(),
    install_requires=[
        "click>=8.1.0",
        "pandas>=2.0.0",
        "openpyxl>=3.1.0",
        "tabulate>=0.9.0",
    ],
    entry_points={
        "console_scripts": [
            "csv-validator=csv_validator.cli:cli",
        ],
    },
    python_requires=">=3.8",
)
