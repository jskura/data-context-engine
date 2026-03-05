import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { ROLES, DEFAULT_ROLE } from "../shared/roles";
import { API_BASE_URL } from "../shared/constants";

function Options() {
  const [apiUrl, setApiUrl] = useState(API_BASE_URL);
  const [role, setRole] = useState(DEFAULT_ROLE);
  const [userId, setUserId] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    chrome.storage.sync.get(["apiUrl", "role", "userId"]).then((data) => {
      if (data.apiUrl) setApiUrl(data.apiUrl);
      if (data.role) setRole(data.role);
      if (data.userId) setUserId(data.userId);
    });
  }, []);

  const handleSave = () => {
    chrome.storage.sync.set({ apiUrl, role, userId });
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  };

  return (
    <div style={{ maxWidth: 480, margin: "40px auto", fontFamily: "system-ui, sans-serif" }}>
      <h1 style={{ fontSize: 20, fontWeight: 600, marginBottom: 24 }}>
        BigQuery SQL Context Settings
      </h1>

      <div style={{ marginBottom: 16 }}>
        <label style={{ display: "block", fontSize: 13, fontWeight: 500, marginBottom: 4 }}>
          API Base URL
        </label>
        <input
          type="text"
          value={apiUrl}
          onChange={(e) => setApiUrl(e.target.value)}
          style={{
            width: "100%",
            padding: "6px 10px",
            border: "1px solid #d1d5db",
            borderRadius: 4,
            fontSize: 13,
          }}
        />
      </div>

      <div style={{ marginBottom: 16 }}>
        <label style={{ display: "block", fontSize: 13, fontWeight: 500, marginBottom: 4 }}>
          Default Role
        </label>
        <select
          value={role}
          onChange={(e) => setRole(e.target.value)}
          style={{
            width: "100%",
            padding: "6px 10px",
            border: "1px solid #d1d5db",
            borderRadius: 4,
            fontSize: 13,
          }}
        >
          {ROLES.map((r) => (
            <option key={r.id} value={r.id}>
              {r.label} - {r.description}
            </option>
          ))}
        </select>
      </div>

      <div style={{ marginBottom: 24 }}>
        <label style={{ display: "block", fontSize: 13, fontWeight: 500, marginBottom: 4 }}>
          User ID (for personalization)
        </label>
        <input
          type="text"
          value={userId}
          onChange={(e) => setUserId(e.target.value)}
          placeholder="your-email@example.com"
          style={{
            width: "100%",
            padding: "6px 10px",
            border: "1px solid #d1d5db",
            borderRadius: 4,
            fontSize: 13,
          }}
        />
      </div>

      <button
        onClick={handleSave}
        style={{
          padding: "8px 20px",
          backgroundColor: "#1d4ed8",
          color: "white",
          border: "none",
          borderRadius: 4,
          fontSize: 13,
          fontWeight: 500,
          cursor: "pointer",
        }}
      >
        {saved ? "Saved!" : "Save Settings"}
      </button>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<Options />);
