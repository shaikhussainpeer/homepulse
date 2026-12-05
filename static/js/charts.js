
document.addEventListener("DOMContentLoaded", function () {
    // Common chart colors
    const colors = {
        emerald: "#10b981",
        blue: "#38bdf8",
        yellow: "#f59e0b",
        red: "#ef4444",
        purple: "#a78bfa",
        muted: "#94a3b8",
        grid: "rgba(148, 163, 184, 0.12)"
    };

    // Common chart configuration
    Chart.defaults.color = colors.muted;
    Chart.defaults.font.family = "Inter, sans-serif";
    Chart.defaults.plugins.legend.labels.usePointStyle = true;

    function createChart(canvasId, config) {
        const canvas = document.getElementById(canvasId);

        if (!canvas || typeof Chart === "undefined") {
            return null;
        }

        return new Chart(canvas, config);
    }

    // Electricity consumption chart
    const consumptionData = document.getElementById("consumptionChartData");

    if (consumptionData) {
        try {
            const data = JSON.parse(consumptionData.textContent);

            createChart("consumptionChart", {
                type: "line",
                data: {
                    labels: data.labels || [],
                    datasets: [{
                        label: "Energy Consumption (kWh)",
                        data: data.values || [],
                        borderColor: colors.emerald,
                        backgroundColor: "rgba(16, 185, 129, 0.12)",
                        borderWidth: 3,
                        fill: true,
                        tension: 0.4,
                        pointRadius: 4,
                        pointBackgroundColor: colors.emerald
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: true }
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            grid: { color: colors.grid }
                        },
                        x: {
                            grid: { display: false }
                        }
                    }
                }
            });
        } catch (error) {
            console.error("Consumption chart error:", error);
        }
    }

    // Appliance usage distribution
    const applianceData = document.getElementById("applianceChartData");

    if (applianceData) {
        try {
            const data = JSON.parse(applianceData.textContent);

            createChart("applianceChart", {
                type: "doughnut",
                data: {
                    labels: data.labels || [],
                    datasets: [{
                        data: data.values || [],
                        backgroundColor: [
                            colors.emerald,
                            colors.blue,
                            colors.yellow,
                            colors.purple,
                            colors.red
                        ],
                        borderColor: "#17283b",
                        borderWidth: 3,
                        hoverOffset: 8
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: "bottom"
                        }
                    },
                    cutout: "65%"
                }
            });
        } catch (error) {
            console.error("Appliance chart error:", error);
        }
    }

    // Monthly electricity bill chart
    const billData = document.getElementById("billChartData");

    if (billData) {
        try {
            const data = JSON.parse(billData.textContent);

            createChart("billChart", {
                type: "bar",
                data: {
                    labels: data.labels || [],
                    datasets: [{
                        label: "Electricity Bill (₹)",
                        data: data.values || [],
                        backgroundColor: colors.blue,
                        borderRadius: 7,
                        maxBarThickness: 45
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: true }
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            grid: { color: colors.grid }
                        },
                        x: {
                            grid: { display: false }
                        }
                    }
                }
            });
        } catch (error) {
            console.error("Bill chart error:", error);
        }
    }

    // Energy comparison chart
    const comparisonData = document.getElementById("comparisonChartData");

    if (comparisonData) {
        try {
            const data = JSON.parse(comparisonData.textContent);

            createChart("comparisonChart", {
                type: "bar",
                data: {
                    labels: data.labels || [],
                    datasets: [{
                        label: "Monthly Energy (kWh)",
                        data: data.values || [],
                        backgroundColor: colors.emerald,
                        borderRadius: 7
                    }]
                },
                options: {
                    indexAxis: "y",
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: true }
                    },
                    scales: {
                        x: {
                            beginAtZero: true,
                            grid: { color: colors.grid }
                        },
                        y: {
                            grid: { display: false }
                        }
                    }
                }
            });
        } catch (error) {
            console.error("Comparison chart error:", error);
        }
    }
});
