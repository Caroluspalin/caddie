export class ApiError extends Error {
  constructor(message, fields = [], status = 0) {
    super(message);
    this.fields = fields;
    this.status = status;
  }
}

/** Kutsuu Caddie-API:a. Tilaa muuttavat pyynnöt saavat X-Caddie-otsakkeen (CSRF-suoja). */
export async function api(path, { method = "GET", body } = {}) {
  const opts = { method, headers: {} };
  if (method !== "GET") opts.headers["X-Caddie"] = "1";
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, opts);
  } catch {
    throw new ApiError("Ei yhteyttä palvelimeen. Tarkista verkkoyhteys.");
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* tyhjä vastaus */
  }
  if (!res.ok) throw new ApiError(data?.error || "Jokin meni vikaan. Yritä uudelleen.", data?.fields || [], res.status);
  return data;
}
