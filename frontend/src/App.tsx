import React from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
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
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";

export const App: React.FC = () => (
  <BrowserRouter>
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route
          path="/*"
          element={
            <ProtectedRoute>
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
            </ProtectedRoute>
          }
        />
      </Routes>
    </AuthProvider>
  </BrowserRouter>
);

export default App;
