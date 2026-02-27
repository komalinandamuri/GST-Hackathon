# 🧠 Intelligent GST Reconciliation using Knowledge Graphs

## 🚩 Problem Statement

GST reconciliation in India is complex, manual, and error-prone. Businesses must validate invoices, tax returns (GSTR-1, GSTR-2B, GSTR-3B), e-way bills, and payments across multiple systems.

Traditional relational systems struggle to trace multi-hop relationships between invoices, vendors, and tax filings.

---

## 💡 Our Solution

We built a **Knowledge Graph-based GST Reconciliation Engine** that models GST data as interconnected entities and relationships.

Using graph traversal, our system can:

- ✅ Validate invoice-to-tax-payment chains  
- 🔍 Detect mismatches between GSTR-1, GSTR-2B, and GSTR-3B  
- 🚨 Identify suspicious transaction patterns  
- 🔄 Perform multi-hop reconciliation  
- 📊 Provide visual graph insights via dashboard  

---

## 🧠 Why Knowledge Graph?

Unlike traditional databases, a Knowledge Graph allows:

- Multi-hop traversal across invoice relationships  
- Pattern detection for fraud and anomalies  
- Explainable reconciliation logic  
- Real-time mismatch tracing  
- Relationship-first modeling of GST entities  

This makes GST validation faster, smarter, and more transparent.

---

## 🏗️ System Architecture

```
CSV GST Data
      ↓
Python ETL & Processing
      ↓
Neo4j Graph Database
      ↓
Reconciliation Engine (Cypher Queries)
      ↓
React Dashboard Visualization
```

---

## 🛠 Tech Stack

**Backend**
- Python  
- Graph Data Modeling  
- Cypher Queries  

**Database**
- Neo4j (Graph Database)

**Frontend**
- React + Vite  
- Interactive Dashboard  

**Data**
- GST CSV Files (Invoices, GSTR1, GSTR2B, GSTR3B, E-Way Bills)

---

## 📂 Project Structure

```
acmhackathon/
│
├── gst-graph-recon/
│   ├── data/                  # GST CSV datasets
│   ├── ingestion/             # Data loading scripts
│   ├── reconciliation/        # Validation logic
│   └── app.py                 # Backend entry point
│
├── react-dashboard/
│   ├── src/
│   └── package.json
│
└── README.md
```

---

## ⚙️ How to Run the Project

### 🔹 1. Start Neo4j
Ensure Neo4j is running locally.

Default:
```
http://localhost:7474
```

---

### 🔹 2. Backend Setup

```
cd gst-graph-recon
pip install -r requirements.txt
python app.py
```

---

### 🔹 3. Frontend Setup

```
cd react-dashboard
npm install
npm run dev
```

---

## 🔍 Core Features

- 🔗 Invoice to Tax Payment Chain Validation  
- 📊 GSTR-1 vs GSTR-2B Mismatch Detection  
- 🧾 Purchase Register Cross-Verification  
- 🕵️ Suspicious Pattern Detection  
- 📈 Graph-based Visualization Dashboard  
- 🔎 Multi-hop GST Relationship Traversal  

---

## 🚀 Innovation Highlights

- Knowledge Graph modeling of GST entities  
- Relationship-based fraud detection  
- Explainable reconciliation logic  
- Scalable graph traversal engine  
- Visual insight dashboard  

---

## 📈 Future Enhancements

- AI-based anomaly detection  
- Real-time GST API integration  
- Risk scoring model  
- Scalable cloud deployment  
- Automated compliance reporting  

---

## 👩‍💻 Team

Built for ACM Hackathon  
By: Komali Nandamuri & Team  

---

## 📜 License

This project was developed for academic and hackathon purposes.
