const form = document.getElementById("uploadForm");
const message = document.getElementById("message");
const result = document.getElementById("result");

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const file = document.getElementById("csvFile").files[0];
  if (!file) return;

  const data = new FormData();
  data.append("file", file);

  message.textContent = "Analyzing...";
  result.classList.add("hidden");

  try {
    const response = await fetch("/api/datasets", {
      method: "POST",
      body: data
    });

    const payload = await response.json();

    if (!response.ok) {
      throw new Error(payload.detail || "Upload failed");
    }

    document.getElementById("rows").textContent = payload.rows;
    document.getElementById("columns").textContent = payload.columns.length;
    document.getElementById("quality").textContent = `${payload.quality_score}%`;
    document.getElementById("anomalyCount").textContent = payload.anomalies.length;
    document.getElementById("completeness").textContent = `${payload.completeness}%`;
    document.getElementById("uniqueness").textContent = `${payload.uniqueness}%`;
    document.getElementById("missing").textContent = payload.missing_cells;
    document.getElementById("duplicates").textContent = payload.duplicate_rows;

    const anomalies = document.getElementById("anomalies");
    anomalies.innerHTML = "";

    if (!payload.anomalies.length) {
      anomalies.innerHTML = "<p>No major numeric anomalies detected.</p>";
    } else {
      payload.anomalies.forEach((item) => {
        const div = document.createElement("div");
        div.className = "anomaly";
        div.innerHTML = `
          <span>Row ${item.row}: ${item.column} = <strong>${item.value}</strong></span>
          <span class="badge">z=${item.z_score}</span>
        `;
        anomalies.appendChild(div);
      });
    }

    message.textContent = `Stored at: ${payload.storage}`;
    result.classList.remove("hidden");
  } catch (error) {
    message.textContent = error.message;
  }
});
