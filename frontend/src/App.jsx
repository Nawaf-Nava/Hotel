/**
 * App Component - Main application with routing
 *
 * Features:
 * - Global toast notification system using notistack
 * - Authentication state management
 * - Protected and public routes
 * - Consistent layout structure
 *
 * Edited By:
 * -> Ismail Wasiu Abdul Samad, UWE ID: 24050765
 * -> Ibrahim Waseem, UWE ID: 24053101
 */

import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { SnackbarProvider } from 'notistack';
import { AuthProvider } from './context/AuthContext';
import { NotificationProvider } from './context/NotificationContext';
import { RoomCartProvider } from './context/RoomCartContext';
import ProtectedRoute from './components/ProtectedRoute';
import GuestOnlyRoute from './components/GuestOnlyRoute';
import { Layout } from './components/layout';
import NotificationInitializer from './components/NotificationInitializer';

// Public pages
import Home from './pages/Home';
import Login from './pages/auth/Login';
import Register from './pages/auth/Register';
import EmailVerification from './pages/auth/EmailVerification';

// Protected pages
import Dashboard from './pages/Dashboard';
import Profile from './pages/profile/profile';
import PasswordReset from './pages/profile/PasswordReset';
import PasswordResetConfirm from './pages/profile/PasswordResetConfirm';

// Hotel management pages
import { BookingsList, BookingDetail } from './pages/bookings';

// Admin pages
import UserManagement from './pages/Admin/UserManagement';
import HotelManagement from './pages/Admin/HotelManagement';
import HotelManagePage from './pages/Admin/HotelManagePage';

// Manager pages
import ManagerHotelView from './pages/Manager/ManagerHotelView';
import ManagerStaffManagement from './pages/Manager/ManagerStaffManagement';

// Staff pages
import RoomManagement from './pages/Staff/RoomManagement';
import StaffPhoneBooking from './pages/Staff/StaffPhoneBooking';

// Guest pages
import BrowseRooms from './pages/guest/BrowseRooms';
import RoomDetails from './pages/guest/RoomDetails';
import BookingConfirmation from './pages/guest/BookingConfirmation';
import Checkout from './pages/guest/Checkout';
import Reservation from './pages/guest/Reservation';
import MyBookings from './pages/guest/MyBookings';
import BookingDetails from './pages/guest/BookingDetails';

// Report pages
import ReportsDashboard from './pages/reports/ReportsDashboard';
import OccupancyReport from './pages/reports/OccupancyReport';
import RevenueReport from './pages/reports/RevenueReport';
import AnalyticsDashboard from './pages/reports/AnalyticsDashboard';

// Settings page
import Settings from './pages/settings/Settings';

// Module pages
import RestaurantPOS from './pages/restaurants/RestaurantPOS';
import GuestServicesPage from './pages/guest-services/GuestServicesPage';
import StaffScheduling from './pages/staff/StaffScheduling';
import SmartLocksPage from './pages/staff/SmartLocksPage';
import SecurityCenter from './pages/security/SecurityCenter';
import AuditLogs from './pages/admin/AuditLogs';

// Profile Route Guard - redirects staff/manager/admin to settings
import { useAuth } from './context/AuthContext';

const GuestProfileRoute = ({ children }) => {
  const { user } = useAuth();

  // Redirect staff/manager/admin to settings page
  if (user && ['admin', 'manager', 'staff'].includes(user.role)) {
    return <Navigate to="/settings" replace />;
  }

  return children;
};

function App() {
  return (
    <SnackbarProvider
      maxSnack={3}
      anchorOrigin={{
        vertical: 'top',
        horizontal: 'right',
      }}
      autoHideDuration={3000}
    >
      <NotificationInitializer />
      <AuthProvider>
        <NotificationProvider>
          <RoomCartProvider>
          <Router>
          <Layout>
            <Routes>
              {/* Public Routes - Guest Only (Admin/Staff redirected to dashboard) */}
              <Route path="/" element={
                <GuestOnlyRoute>
                  <Home />
                </GuestOnlyRoute>
              } />
              <Route path="/login" element={<Login />} />
              <Route path="/register" element={<Register />} />
              <Route path="/verify-email" element={<EmailVerification />} />

              {/* === PASSWORD RESET ROUTES (MUST BE PUBLIC) === */}
              <Route
                path="/auth/password-reset"
                element={<PasswordReset />}
              />
              <Route
                path="/auth/password-reset-confirm/:uid/:token"
                element={<PasswordResetConfirm />}
              />

              {/* ============================================== */}

              {/* Protected Routes */}
              <Route
                path="/dashboard"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager', 'staff']}>
                    <Dashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/profile"
                element={
                  <ProtectedRoute>
                    <GuestProfileRoute>
                      <Profile />
                    </GuestProfileRoute>
                  </ProtectedRoute>
                }
              />

              {/* Admin Route - User Management */}
              <Route
                path="/admin/users"
                element={
                  <ProtectedRoute requiredRole="admin">
                    <UserManagement />
                  </ProtectedRoute>
                }
              />

              {/* Admin Route - Hotel Management */}
              <Route
                path="/admin/hotels"
                element={
                  <ProtectedRoute requiredRole="admin">
                    <HotelManagement />
                  </ProtectedRoute>
                }
              />

              {/* Admin Route - Hotel Manage Page */}
              <Route
                path="/admin/hotels/:id/manage"
                element={
                  <ProtectedRoute requiredRole="admin">
                    <HotelManagePage />
                  </ProtectedRoute>
                }
              />

              {/* Manager Routes */}
              <Route
                path="/manager/hotel"
                element={
                  <ProtectedRoute requiredRole="manager">
                    <ManagerHotelView />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/manager/staff"
                element={
                  <ProtectedRoute requiredRole="manager">
                    <ManagerStaffManagement />
                  </ProtectedRoute>
                }
              />

              {/* Settings (Admin/Manager/Staff) */}
              <Route
                path="/settings"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager', 'staff']}>
                    <Settings />
                  </ProtectedRoute>
                }
              />

              {/* Guest Portal Routes - Public (no login required to browse) */}
              {/* Admin/Staff are redirected to dashboard */}
              <Route path="/guest/rooms" element={
                <GuestOnlyRoute>
                  <BrowseRooms />
                </GuestOnlyRoute>
              } />
              <Route path="/guest/rooms/:id" element={
                <GuestOnlyRoute>
                  <RoomDetails />
                </GuestOnlyRoute>
              } />

              {/* Guest Portal Routes - Protected (login required) */}
              {/* Reservation page (multi-room cart management) */}
              <Route
                path="/guest/reservation"
                element={
                  <ProtectedRoute>
                    <Reservation />
                  </ProtectedRoute>
                }
              />
              {/* Legacy cart-based checkout (deprecated - redirects to reservation) */}
              <Route
                path="/guest/checkout"
                element={
                  <ProtectedRoute>
                    <Checkout />
                  </ProtectedRoute>
                }
              />
              {/* Booking confirmation / payment page */}
              <Route
                path="/guest/booking-confirmation"
                element={
                  <ProtectedRoute>
                    <BookingConfirmation />
                  </ProtectedRoute>
                }
              />
              {/* Single room booking confirmation (immediate book flow) */}
              <Route
                path="/guest/booking/:id/confirm"
                element={
                  <ProtectedRoute>
                    <BookingConfirmation />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/guest/my-bookings"
                element={
                  <ProtectedRoute>
                    <MyBookings />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/guest/booking/:id"
                element={
                  <ProtectedRoute>
                    <BookingDetails />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/guest/profile"
                element={
                  <ProtectedRoute>
                    <Profile />
                  </ProtectedRoute>
                }
              />

              {/* Reports (Manager/Admin) */}
              <Route
                path="/reports"
                element={
                  <ProtectedRoute allowedRoles={['manager', 'admin']}>
                    <ReportsDashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/reports/occupancy"
                element={
                  <ProtectedRoute allowedRoles={['manager', 'admin']}>
                    <OccupancyReport />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/reports/revenue"
                element={
                  <ProtectedRoute allowedRoles={['manager', 'admin']}>
                    <RevenueReport />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/reports/analytics"
                element={
                  <ProtectedRoute allowedRoles={['manager', 'admin']}>
                    <AnalyticsDashboard />
                  </ProtectedRoute>
                }
              />

              {/* Bookings Management - Staff Only */}
              <Route
                path="/bookings"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager', 'staff']}>
                    <BookingsList />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/bookings/:id"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager', 'staff']}>
                    <BookingDetail />
                  </ProtectedRoute>
                }
              />

              {/* Staff phone reservations */}
              <Route
                path="/staff/phone-booking"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager', 'staff']}>
                    <StaffPhoneBooking />
                  </ProtectedRoute>
                }
              />

              {/* Room Management (Staff/Manager/Admin) */}
              <Route
                path="/staff/rooms"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager', 'staff']}>
                    <RoomManagement />
                  </ProtectedRoute>
                }
              />

              {/* Restaurant / POS & Room Service (Staff/Manager/Admin) */}
              <Route
                path="/restaurants"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager', 'staff']}>
                    <RestaurantPOS />
                  </ProtectedRoute>
                }
              />

              {/* Guest Extra Services management (Staff/Manager/Admin) */}
              <Route
                path="/guest-services"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager', 'staff']}>
                    <GuestServicesPage />
                  </ProtectedRoute>
                }
              />

              {/* Smart Locks & Room Access (Staff/Manager/Admin) */}
              <Route
                path="/staff/smart-locks"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager', 'staff']}>
                    <SmartLocksPage />
                  </ProtectedRoute>
                }
              />

              {/* Security Center (Manager/Admin) */}
              <Route
                path="/security"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager']}>
                    <SecurityCenter />
                  </ProtectedRoute>
                }
              />

              {/* Staff Scheduling (Staff view own shifts; managers/admins manage) */}
              <Route
                path="/staff/scheduling"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'manager', 'staff']}>
                    <StaffScheduling />
                  </ProtectedRoute>
                }
              />

              {/* Audit Logs (Admin only) */}
              <Route
                path="/admin/audit-logs"
                element={
                  <ProtectedRoute requiredRole="admin">
                    <AuditLogs />
                  </ProtectedRoute>
                }
              />

              {/* Guest Room Service ordering */}
              <Route
                path="/guest/room-service"
                element={
                  <ProtectedRoute>
                    <GuestOnlyRoute>
                      <RestaurantPOS />
                    </GuestOnlyRoute>
                  </ProtectedRoute>
                }
              />

              {/* Guest Extra Services requests */}
              <Route
                path="/guest/services"
                element={
                  <ProtectedRoute>
                    <GuestOnlyRoute>
                      <GuestServicesPage />
                    </GuestOnlyRoute>
                  </ProtectedRoute>
                }
              />

              {/* Catch-all redirect */}
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Layout>
          </Router>
          </RoomCartProvider>
        </NotificationProvider>
      </AuthProvider>
    </SnackbarProvider>
  );
}

export default App;
