import React from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { DashboardPage } from "./pages/DashboardPage";
import { CustomersPage } from "./pages/CustomersPage";
import { CustomerDetailsPage } from "./pages/CustomerDetailsPage";
import { PoliciesPage } from "./pages/PoliciesPage";
import { PolicyDetailsPage } from "./pages/PolicyDetailsPage";
import { ClaimsPage } from "./pages/ClaimsPage";
import { ClaimDetailsPage } from "./pages/ClaimDetailsPage";
import { DocumentsPage } from "./pages/DocumentsPage";
import { PolicyAssistantPage } from "./pages/PolicyAssistantPage";
import { ClaimInvestigationPage } from "./pages/ClaimInvestigationPage";

export const App: React.FC = () => (
  <BrowserRouter>
    <Layout>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/customers" element={<CustomersPage />} />
        <Route path="/customers/:id" element={<CustomerDetailsPage />} />
        <Route path="/policies" element={<PoliciesPage />} />
        <Route path="/policies/:id" element={<PolicyDetailsPage />} />
        <Route path="/claims" element={<ClaimsPage />} />
        <Route path="/claims/:id" element={<ClaimDetailsPage />} />
        <Route path="/documents" element={<DocumentsPage />} />
        <Route path="/assistant" element={<PolicyAssistantPage />} />
        <Route path="/investigate" element={<ClaimInvestigationPage />} />
      </Routes>
    </Layout>
  </BrowserRouter>
);

export default App;
