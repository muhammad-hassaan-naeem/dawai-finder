import { useState, useEffect, useRef, useCallback } from "react";
import { api } from "./api";

// ── Constants ─────────────────────────────────────────────────────────────────

const CAT_ICONS = {
  "Analgesic":               "💊",
  "Antibiotic":              "🦠",
  "Proton Pump Inhibitor":   "🫁",
  "Antidiabetic":            "🩸",
  "Statin":                  "❤️",
  "Antihypertensive":        "🫀",
  "NSAID":                   "🔥",
  "Antihistamine":           "🌿",
  "Respiratory":             "🫧",
  "Psychotropic":            "🧠",
  "Corticosteroid":          "⚗️",
  "Anticoagulant":           "🩹",
  "Antifungal":              "🍄",
  "Antiviral":               "🧬",
  "Thyroid":                 "🦋",
  "Diuretic":                "💧",
  "Gastroenterology":        "🫙",
  "Vitamins & Supplements":  "🌟",
  "Sexual Health":           "💙",
  "Neuropathic Pain":        "⚡",
  "General":                 "💉",
};
const catIcon = (c) => CAT_ICONS[c] || "💉";

const RETAILER_COLORS = { Dvago: "#7C3AED", Dawaai: "#0B4F5E", Sehat: "#16a34a" };

const EXAMPLE_SEARCHES = [
  "Augmentin", "Lipitor", "Panadol", "Zithromax",
  "Norvasc", "Glucophage", "Zyrtec", "Singulair",
];

// ── Small reusable components ─────────────────────────────────────────────────

function SavingsBadge({ pct }) {
  if (!pct || pct <= 0) return null;
  const bg = pct >= 60 ? "#16a34a" : pct >= 30 ? "#0B4F5E" : "#E8882A";
  return (
    <span style={{
      background: bg, color: "#fff", borderRadius: 6,
      padding: "3px 10px", fontSize: 11, fontWeight: 800,
      letterSpacing: "0.04em", marginLeft: 8, verticalAlign: "middle",
      display: "inline-block", animation: "popIn 0.35s cubic-bezier(.34,1.56,.64,1)",
    }}>
      Save {pct}%
    </span>
  );
}

function RetailerPill({ r }) {
  const bg = RETAILER_COLORS[r.retailer] || "#555";
  return (
    <span style={{
      background: bg, color: "#fff", borderRadius: 20,
      padding: "3px 12px", fontSize: 11, fontWeight: 600,
      marginRight: 6, marginBottom: 4, display: "inline-block",
    }}>
      {r.retailer} · Rs {Number(r.price_pkr).toLocaleString()}
    </span>
  );
}

function BrandCard({ brand, isTarget, refMrp }) {
  const savings = !isTarget && refMrp && brand.mrp_pkr < refMrp
    ? Math.round((1 - brand.mrp_pkr / refMrp) * 100)
    : null;

  return (
    <div
      style={{
        background:   isTarget ? "linear-gradient(135deg,#0B4F5E,#0d6b80)" : "#fff",
        color:        isTarget ? "#fff" : "#1a2e35",
        border:       isTarget ? "none" : "1.5px solid #e2edf0",
        borderRadius: 14,
        padding:      "20px 22px",
        marginBottom: 12,
        boxShadow:    isTarget ? "0 8px 32px rgba(11,79,94,0.25)" : "0 2px 8px rgba(0,0,0,0.05)",
        position:     "relative",
        overflow:     "hidden",
        transition:   "box-shadow 0.2s, transform 0.2s",
        cursor:       isTarget ? "default" : "default",
      }}
      onMouseEnter={e => {
        if (!isTarget) {
          e.currentTarget.style.boxShadow = "0 8px 24px rgba(0,0,0,0.12)";
          e.currentTarget.style.transform = "translateY(-2px)";
        }
      }}
      onMouseLeave={e => {
        e.currentTarget.style.boxShadow = isTarget
          ? "0 8px 32px rgba(11,79,94,0.25)"
          : "0 2px 8px rgba(0,0,0,0.05)";
        e.currentTarget.style.transform = "none";
      }}
    >
      {isTarget && (
        <span style={{
          position: "absolute", top: 12, right: 14,
          fontSize: 10, letterSpacing: "0.12em", textTransform: "uppercase",
          background: "rgba(255,255,255,0.18)", borderRadius: 20,
          padding: "3px 10px", fontWeight: 700,
        }}>
          Searched
        </span>
      )}

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: 18, fontWeight: 800, marginBottom: 3 }}>
            {brand.name}
            {!isTarget && <SavingsBadge pct={savings ?? brand.savings_pct} />}
          </div>
          <div style={{ fontSize: 12, opacity: 0.7, marginBottom: 8 }}>
            {brand.manufacturer} · {brand.form} · {brand.strength}
          </div>
        </div>
        <div style={{ textAlign: "right", flexShrink: 0 }}>
          <div style={{ fontSize: 22, fontWeight: 900, color: isTarget ? "#fff" : "#0B4F5E" }}>
            Rs {Number(brand.mrp_pkr).toLocaleString()}
          </div>
          <div style={{ fontSize: 11, opacity: 0.55, marginTop: 2 }}>MRP / pack</div>
        </div>
      </div>

      {brand.retailer_prices?.length > 0 && (
        <div style={{ marginTop: 10 }}>
          <div style={{
            fontSize: 10, fontWeight: 700, letterSpacing: "0.1em",
            textTransform: "uppercase", opacity: 0.55, marginBottom: 6,
          }}>
            Available at
          </div>
          <div style={{ display: "flex", flexWrap: "wrap" }}>
            {brand.retailer_prices.map(r => <RetailerPill key={r.retailer} r={r} />)}
          </div>
        </div>
      )}
    </div>
  );
}

function StatPill({ label, value, accent }) {
  return (
    <div style={{
      background: "#fff", border: "1.5px solid #e2edf0", borderRadius: 12,
      padding: "14px 20px", textAlign: "center", minWidth: 120,
      boxShadow: "0 2px 8px rgba(0,0,0,0.04)",
    }}>
      <div style={{ fontSize: 26, fontWeight: 900, color: accent || "#0B4F5E" }}>{value}</div>
      <div style={{
        fontSize: 11, color: "#6b8591", marginTop: 2, fontWeight: 700,
        letterSpacing: "0.06em", textTransform: "uppercase",
      }}>
        {label}
      </div>
    </div>
  );
}

function Spinner() {
  return (
    <div style={{ textAlign: "center", padding: "60px 0", animation: "fadeUp 0.3s ease" }}>
      <div style={{
        width: 36, height: 36, border: "3px solid #e2edf0",
        borderTopColor: "#0B4F5E", borderRadius: "50%",
        animation: "spin 0.7s linear infinite",
        margin: "0 auto 14px",
      }} />
      <div style={{ color: "#0B4F5E", fontWeight: 700 }}>Searching medicines…</div>
    </div>
  );
}

// ── Main App ──────────────────────────────────────────────────────────────────

export default function App() {
  const [query,          setQuery]          = useState("");
  const [sugg,           setSugg]           = useState([]);
  const [showSugg,       setShowSugg]       = useState(false);
  const [result,         setResult]         = useState(null);
  const [loading,        setLoading]        = useState(false);
  const [error,          setError]          = useState(null);
  const [stats,          setStats]          = useState(null);
  const [categories,     setCategories]     = useState([]);
  const [activeCategory, setActiveCategory] = useState(null);
  const [browseList,     setBrowseList]     = useState([]);

  const debRef    = useRef(null);
  const inputRef  = useRef(null);

  // Load stats + categories on mount
  useEffect(() => {
    api.stats().then(setStats).catch(() => {});
    api.categories().then(setCategories).catch(() => {});
  }, []);

  // Debounced autocomplete
  useEffect(() => {
    clearTimeout(debRef.current);
    if (query.length < 2) { setSugg([]); return; }
    debRef.current = setTimeout(async () => {
      try {
        const data = await api.autocomplete(query);
        setSugg(data || []);
        setShowSugg(true);
      } catch { setSugg([]); }
    }, 200);
  }, [query]);

  const doSearch = useCallback(async (q) => {
    if (!q || q.trim().length < 2) return;
    setLoading(true);
    setError(null);
    setResult(null);
    setShowSugg(false);
    setActiveCategory(null);
    setBrowseList([]);
    try {
      const data = await api.search(q.trim());
      setResult(data);
    } catch (e) {
      setError(`No medicine found matching "${q}". Try a different name or check spelling.`);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadCategory = async (cat) => {
    setActiveCategory(cat);
    setResult(null);
    try {
      const data = await api.generics(cat);
      setBrowseList(data || []);
    } catch { setBrowseList([]); }
  };

  const handleKey = (e) => {
    if (e.key === "Enter")  { doSearch(query); }
    if (e.key === "Escape") { setShowSugg(false); }
  };

  const pickSugg = (s) => {
    setQuery(s.name);
    setShowSugg(false);
    doSearch(s.name);
  };

  const reset = () => {
    setResult(null);
    setError(null);
    setQuery("");
    setActiveCategory(null);
    setBrowseList([]);
    setTimeout(() => inputRef.current?.focus(), 50);
  };

  // ── Render ──────────────────────────────────────────────────────────────────

  return (
    <div style={{ minHeight: "100vh", background: "#F0F6F8" }}>

      {/* ── Header ── */}
      <header style={{
        background:     "linear-gradient(135deg,#0B4F5E,#0a8fa3)",
        height:         56,
        display:        "flex",
        alignItems:     "center",
        padding:        "0 24px",
        justifyContent: "space-between",
        position:       "sticky",
        top:            0,
        zIndex:         200,
        boxShadow:      "0 2px 12px rgba(0,0,0,0.15)",
      }}>
        <button
          onClick={reset}
          style={{
            display:    "flex",
            alignItems: "center",
            gap:        8,
            background: "none",
            border:     "none",
            cursor:     "pointer",
            padding:    0,
          }}
        >
          <span style={{ fontSize: 20 }}>🏥</span>
          <span style={{ color: "#fff", fontWeight: 900, fontSize: 17, letterSpacing: "-0.01em" }}>
            DawaiFinder
          </span>
          <span style={{
            background:    "rgba(255,255,255,0.18)",
            color:         "#fff",
            fontSize:      9,
            padding:       "2px 7px",
            borderRadius:  10,
            fontWeight:    700,
            letterSpacing: "0.1em",
            textTransform: "uppercase",
          }}>
            PK
          </span>
        </button>
        <span style={{ color: "rgba(255,255,255,0.6)", fontSize: 11 }}>
          Generic · Price Transparency · DRAP-based
        </span>
      </header>

      {/* ── Hero Search ── */}
      <div style={{
        background: "linear-gradient(160deg,#0B4F5E,#0d6b80)",
        padding:    "44px 24px 52px",
        textAlign:  "center",
      }}>
        <h1 style={{
          color:         "#fff",
          fontSize:      "clamp(20px,4vw,32px)",
          fontWeight:    900,
          marginBottom:  8,
          letterSpacing: "-0.02em",
          lineHeight:    1.2,
        }}>
          Find affordable generic medicines
        </h1>
        <p style={{ color: "rgba(255,255,255,0.68)", fontSize: 14, marginBottom: 26 }}>
          Same active ingredient · fraction of the brand price
        </p>

        {/* Search box */}
        <div style={{ position: "relative", maxWidth: 540, margin: "0 auto" }}>
          <div style={{
            display:    "flex",
            background: "#fff",
            borderRadius: 12,
            boxShadow:  "0 8px 32px rgba(0,0,0,0.2)",
            overflow:   "hidden",
          }}>
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={e => setQuery(e.target.value)}
              onKeyDown={handleKey}
              onFocus={() => sugg.length > 0 && setShowSugg(true)}
              onBlur={() => setTimeout(() => setShowSugg(false), 150)}
              placeholder="Search brand or generic name — e.g. Augmentin, Panadol…"
              style={{
                flex:       1,
                border:     "none",
                padding:    "15px 16px",
                fontSize:   14,
                background: "transparent",
                color:      "#1a2e35",
                outline:    "none",
              }}
            />
            <button
              onClick={() => doSearch(query)}
              style={{
                background:  "#E8882A",
                border:      "none",
                padding:     "0 26px",
                cursor:      "pointer",
                fontSize:    20,
                color:       "#fff",
                fontWeight:  900,
                transition:  "background 0.15s",
                flexShrink:  0,
              }}
              onMouseEnter={e => e.currentTarget.style.background = "#d47820"}
              onMouseLeave={e => e.currentTarget.style.background = "#E8882A"}
            >
              →
            </button>
          </div>

          {/* Autocomplete dropdown */}
          {showSugg && sugg.length > 0 && (
            <div style={{
              position:     "absolute",
              top:          "calc(100% + 4px)",
              left:         0,
              right:        0,
              background:   "#fff",
              borderRadius: 10,
              boxShadow:    "0 8px 32px rgba(0,0,0,0.18)",
              zIndex:       300,
              overflow:     "hidden",
              border:       "1px solid #e2edf0",
              textAlign:    "left",
            }}>
              {sugg.map((s, i) => (
                <div
                  key={i}
                  onMouseDown={() => pickSugg(s)}
                  style={{
                    padding:       "10px 16px",
                    cursor:        "pointer",
                    borderBottom:  i < sugg.length - 1 ? "1px solid #f0f4f6" : "none",
                    display:       "flex",
                    justifyContent:"space-between",
                    alignItems:    "center",
                    transition:    "background 0.1s",
                  }}
                  onMouseEnter={e => e.currentTarget.style.background = "#f0f9fc"}
                  onMouseLeave={e => e.currentTarget.style.background = "#fff"}
                >
                  <div>
                    <span style={{ fontWeight: 700, color: "#0B4F5E" }}>{s.name}</span>
                    <span style={{ color: "#999", fontSize: 12, marginLeft: 6 }}>{s.manufacturer}</span>
                  </div>
                  <span style={{
                    fontSize:     11,
                    color:        "#6b8591",
                    background:   "#eef6f8",
                    padding:      "2px 8px",
                    borderRadius: 8,
                    flexShrink:   0,
                    marginLeft:   8,
                  }}>
                    {s.generic_name} · {s.strength}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* ── Stats bar ── */}
      {stats && (
        <div style={{
          background:     "#fff",
          borderBottom:   "1px solid #e2edf0",
          padding:        "14px 24px",
          display:        "flex",
          justifyContent: "center",
          gap:            12,
          flexWrap:       "wrap",
        }}>
          <StatPill label="Generic Salts"      value={stats.total_generics}          accent="#0B4F5E" />
          <StatPill label="Brand Names"        value={stats.total_brands}            accent="#E8882A" />
          <StatPill label="Retailer Listings"  value={stats.total_retailer_listings} accent="#7C3AED" />
          <StatPill label="Categories"         value={stats.categories}              accent="#16a34a" />
        </div>
      )}

      {/* ── Main content ── */}
      <div style={{ maxWidth: 1080, margin: "0 auto", padding: "28px 20px 60px" }}>

        {loading && <Spinner />}

        {error && (
          <div style={{
            background:   "#fff5f5",
            border:       "1.5px solid #fca5a5",
            borderRadius: 12,
            padding:      "18px 22px",
            color:        "#b91c1c",
            animation:    "fadeUp 0.3s ease",
            marginBottom: 20,
          }}>
            ⚠️ {error}
          </div>
        )}

        {/* ── Search Results ── */}
        {result && (
          <div style={{ animation: "fadeUp 0.4s ease" }}>

            {result.fuzzy_corrected && (
              <div style={{
                background:   "#fffbeb",
                border:       "1.5px solid #fcd34d",
                borderRadius: 10,
                padding:      "10px 16px",
                marginBottom: 14,
                fontSize:     13,
                color:        "#92400e",
              }}>
                💡 Showing results for <strong>{result.matched_brand.name}</strong> — closest match to "{result.original_query}"
              </div>
            )}

            {/* Generic salt banner */}
            <div style={{
              background:   "linear-gradient(90deg,#e8f4f8,#f0fafb)",
              border:       "1.5px solid #c4e2ea",
              borderRadius: 12,
              padding:      "14px 20px",
              marginBottom: 20,
              display:      "flex",
              alignItems:   "center",
              gap:          12,
              flexWrap:     "wrap",
            }}>
              <span style={{ fontSize: 30 }}>{catIcon(result.generic.category)}</span>
              <div style={{ flex: 1, minWidth: 180 }}>
                <div style={{
                  fontSize:      10,
                  fontWeight:    700,
                  letterSpacing: "0.1em",
                  textTransform: "uppercase",
                  color:         "#0B4F5E",
                  opacity:       0.65,
                }}>
                  Active Ingredient (Generic Salt)
                </div>
                <div style={{ fontSize: 20, fontWeight: 900, color: "#0B4F5E" }}>
                  {result.generic.name}
                </div>
                <div style={{ fontSize: 12, color: "#6b8591" }}>{result.generic.category}</div>
              </div>
              <div style={{ textAlign: "right" }}>
                <div style={{ fontWeight: 700, color: "#0B4F5E", fontSize: 14 }}>
                  {result.alternatives.length + 1} brands found
                </div>
                {result.alternatives.length > 0 && (
                  <div style={{ fontSize: 12, color: "#6b8591" }}>
                    Cheapest alternative: Rs {Math.min(...result.alternatives.map(a => a.mrp_pkr)).toLocaleString()}
                  </div>
                )}
              </div>
            </div>

            {/* Two-column layout */}
            <div style={{
              display:             "grid",
              gridTemplateColumns: "1fr 1fr",
              gap:                 20,
            }}>
              <div>
                <div style={{
                  fontSize:      11,
                  fontWeight:    700,
                  letterSpacing: "0.1em",
                  textTransform: "uppercase",
                  color:         "#6b8591",
                  marginBottom:  10,
                }}>
                  You searched
                </div>
                <BrandCard brand={result.matched_brand} isTarget />
              </div>

              <div>
                <div style={{
                  fontSize:      11,
                  fontWeight:    700,
                  letterSpacing: "0.1em",
                  textTransform: "uppercase",
                  color:         "#6b8591",
                  marginBottom:  10,
                }}>
                  Generic alternatives · cheapest first
                </div>
                {result.alternatives.length === 0 ? (
                  <div style={{ color: "#6b8591", fontSize: 14, paddingTop: 20 }}>
                    No other brands found for this salt yet.
                  </div>
                ) : (
                  result.alternatives.map(a => (
                    <BrandCard key={a.id} brand={a} isTarget={false} refMrp={result.matched_brand.mrp_pkr} />
                  ))
                )}
              </div>
            </div>

            <button
              onClick={reset}
              style={{
                marginTop:    20,
                background:   "transparent",
                border:       "1.5px solid #c4e2ea",
                borderRadius: 8,
                padding:      "8px 18px",
                cursor:       "pointer",
                color:        "#0B4F5E",
                fontWeight:   600,
                fontSize:     13,
                transition:   "all 0.15s",
              }}
              onMouseEnter={e => { e.currentTarget.style.background = "#0B4F5E"; e.currentTarget.style.color = "#fff"; }}
              onMouseLeave={e => { e.currentTarget.style.background = "transparent"; e.currentTarget.style.color = "#0B4F5E"; }}
            >
              ← New search
            </button>
          </div>
        )}

        {/* ── Browse / Home ── */}
        {!result && !loading && (
          <div style={{ animation: "fadeUp 0.4s ease" }}>

            {/* Category pills */}
            <h2 style={{ fontSize: 16, fontWeight: 800, color: "#1a2e35", marginBottom: 12 }}>
              Browse by Category
            </h2>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 24 }}>
              {categories.map(cat => (
                <button
                  key={cat}
                  onClick={() => loadCategory(cat)}
                  style={{
                    border:       `1.5px solid ${activeCategory === cat ? "#0B4F5E" : "#c4e2ea"}`,
                    background:   activeCategory === cat ? "#0B4F5E" : "#fff",
                    color:        activeCategory === cat ? "#fff" : "#0B4F5E",
                    borderRadius: 20,
                    padding:      "7px 14px",
                    cursor:       "pointer",
                    fontSize:     13,
                    fontWeight:   600,
                    transition:   "all 0.15s",
                  }}
                  onMouseEnter={e => {
                    if (activeCategory !== cat) {
                      e.currentTarget.style.background = "#0B4F5E";
                      e.currentTarget.style.color = "#fff";
                    }
                  }}
                  onMouseLeave={e => {
                    if (activeCategory !== cat) {
                      e.currentTarget.style.background = "#fff";
                      e.currentTarget.style.color = "#0B4F5E";
                    }
                  }}
                >
                  {catIcon(cat)} {cat}
                </button>
              ))}
            </div>

            {/* Generic list for selected category */}
            {browseList.length > 0 && (
              <div style={{ marginBottom: 32 }}>
                <h3 style={{ fontSize: 14, fontWeight: 700, color: "#1a2e35", marginBottom: 10 }}>
                  {activeCategory} — Generic Salts
                </h3>
                <div style={{
                  background:   "#fff",
                  borderRadius: 12,
                  border:       "1.5px solid #e2edf0",
                  overflow:     "hidden",
                }}>
                  {browseList.map((g, i) => (
                    <div
                      key={g.id}
                      onClick={() => { setQuery(g.name); doSearch(g.name); }}
                      style={{
                        padding:       "13px 18px",
                        cursor:        "pointer",
                        borderBottom:  i < browseList.length - 1 ? "1px solid #f0f4f6" : "none",
                        display:       "flex",
                        justifyContent:"space-between",
                        alignItems:    "center",
                        transition:    "background 0.1s",
                      }}
                      onMouseEnter={e => e.currentTarget.style.background = "#e8f4f8"}
                      onMouseLeave={e => e.currentTarget.style.background = "#fff"}
                    >
                      <div>
                        <span style={{ fontWeight: 700, color: "#0B4F5E", fontSize: 14 }}>{g.name}</span>
                        <span style={{ color: "#6b8591", fontSize: 11, marginLeft: 8 }}>{g.category}</span>
                      </div>
                      <span style={{
                        background:   "#e8f4f8",
                        color:        "#0B4F5E",
                        borderRadius: 8,
                        padding:      "3px 10px",
                        fontSize:     12,
                        fontWeight:   600,
                      }}>
                        {g.brand_count} brands →
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* How it works */}
            {!activeCategory && (
              <>
                <h2 style={{ fontSize: 16, fontWeight: 800, color: "#1a2e35", marginBottom: 16 }}>
                  How DawaiFinder works
                </h2>
                <div style={{
                  display:             "grid",
                  gridTemplateColumns: "repeat(auto-fit,minmax(210px,1fr))",
                  gap:                 14,
                  marginBottom:        32,
                }}>
                  {[
                    { icon: "🔍", title: "Search any brand",         desc: "Type a brand name — even with typos. Fuzzy matching finds the right medicine." },
                    { icon: "🧪", title: "See the active ingredient", desc: "We identify the generic salt (e.g. Co-Amoxiclav) that makes the medicine work." },
                    { icon: "💰", title: "Compare all generics",      desc: "All brands sharing that salt are listed cheapest first, with savings badges." },
                    { icon: "🛒", title: "Buy from e-pharmacies",     desc: "Live prices from Dvago, Dawaai, and Sehat so you can order right away." },
                  ].map((item, i) => (
                    <div key={i} style={{
                      background:   "#fff",
                      borderRadius: 14,
                      padding:      "18px",
                      border:       "1.5px solid #e2edf0",
                      boxShadow:    "0 2px 8px rgba(0,0,0,0.04)",
                    }}>
                      <div style={{ fontSize: 24, marginBottom: 8 }}>{item.icon}</div>
                      <div style={{ fontWeight: 800, color: "#1a2e35", marginBottom: 5, fontSize: 14 }}>
                        {item.title}
                      </div>
                      <div style={{ color: "#6b8591", fontSize: 13, lineHeight: 1.5 }}>{item.desc}</div>
                    </div>
                  ))}
                </div>

                {/* Example searches */}
                <div>
                  <div style={{
                    fontSize:      12,
                    fontWeight:    700,
                    letterSpacing: "0.08em",
                    textTransform: "uppercase",
                    color:         "#6b8591",
                    marginBottom:  10,
                  }}>
                    Try these examples
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                    {EXAMPLE_SEARCHES.map(ex => (
                      <button
                        key={ex}
                        onClick={() => { setQuery(ex); doSearch(ex); }}
                        style={{
                          background:   "#fff",
                          border:       "1.5px solid #c4e2ea",
                          borderRadius: 20,
                          padding:      "7px 16px",
                          cursor:       "pointer",
                          color:        "#0B4F5E",
                          fontWeight:   600,
                          fontSize:     13,
                          transition:   "all 0.15s",
                        }}
                        onMouseEnter={e => { e.currentTarget.style.background = "#0B4F5E"; e.currentTarget.style.color = "#fff"; }}
                        onMouseLeave={e => { e.currentTarget.style.background = "#fff"; e.currentTarget.style.color = "#0B4F5E"; }}
                      >
                        {ex}
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </div>

      {/* ── Footer ── */}
      <footer style={{
        background:  "#0B4F5E",
        color:       "rgba(255,255,255,0.6)",
        padding:     "24px",
        textAlign:   "center",
        fontSize:    11,
        lineHeight:  1.6,
      }}>
        <div style={{ marginBottom: 3 }}>
          <strong style={{ color: "#fff" }}>DawaiFinder</strong> — Pakistan Generic Medicine &amp; Price Transparency Portal
        </div>
        <div>
          Prices sourced from DRAP Product Price Index · For informational use only · Always consult a licensed pharmacist
        </div>
      </footer>
    </div>
  );
}
