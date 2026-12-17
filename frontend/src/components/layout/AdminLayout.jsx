/**
 * Admin Layout Component - Modern Dashboard layout for Staff/Manager/Admin
 *
 * Features:
 * - Collapsible sidebar navigation
 * - Clean top app bar with notifications
 * - Responsive design with mobile drawer
 * - Persisted sidebar state
 *
 * Created By: Ismail Wasiu Abdul Samad, UWE ID: 24050765
 */

import { useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useNotificationContext } from '../../context/NotificationContext';
import Sidebar, { DRAWER_WIDTH_EXPANDED, DRAWER_WIDTH_COLLAPSED } from './Sidebar';
import {
  Box,
  AppBar,
  Toolbar,
  Typography,
  IconButton,
  Menu,
  MenuItem,
  Avatar,
  Divider,
  Badge,
  Tooltip,
  alpha,
  Button,
  ListItemIcon,
  ListItemText,
  useTheme,
} from '@mui/material';
import {
  Menu as MenuIcon,
  AccountCircle,
  Logout as LogoutIcon,
  Settings as SettingsIcon,
  Notifications as NotificationsIcon,
  KeyboardArrowDown as ArrowDownIcon,
  PersonAdd as PersonAddIcon,
  PersonRemove as PersonRemoveIcon,
  DeleteSweep as ClearAllIcon,
  Circle as UnreadIcon,
  AddBusiness as HotelAddIcon,
  RemoveCircle as HotelRemoveIcon,
  EventNote as BookingIcon,
  Cancel as CancelIcon,
  Login as CheckInIcon,
  Logout as CheckOutIcon,
  Payment as PaymentIcon,
} from '@mui/icons-material';

// Helper function to format relative time
const formatRelativeTime = (timestamp) => {
  const now = new Date();
  const date = new Date(timestamp);
  const diffMs = now - date;
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMs / 3600000);
  const diffDays = Math.floor(diffMs / 86400000);

  if (diffMins < 1) return 'Just now';
  if (diffMins < 60) return `${diffMins} min${diffMins > 1 ? 's' : ''} ago`;
  if (diffHours < 24) return `${diffHours} hour${diffHours > 1 ? 's' : ''} ago`;
  if (diffDays < 7) return `${diffDays} day${diffDays > 1 ? 's' : ''} ago`;
  return date.toLocaleDateString();
};

const AdminLayout = ({ children }) => {
  const theme = useTheme();
  const { user, logout } = useAuth();
  const { notifications, unreadCount, markAsRead } = useNotificationContext();
  const navigate = useNavigate();
  const location = useLocation();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [anchorElUser, setAnchorElUser] = useState(null);
  const [anchorElNotifications, setAnchorElNotifications] = useState(null);

  // Page transition state
  const [isPageTransitioning, setIsPageTransitioning] = useState(false);
  const [displayChildren, setDisplayChildren] = useState(children);
  const previousPathRef = useRef(location.pathname);

  // Sidebar collapse state - persisted in localStorage
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    const saved = localStorage.getItem('sidebarCollapsed');
    return saved ? JSON.parse(saved) : false;
  });

  // Persist sidebar state
  useEffect(() => {
    localStorage.setItem('sidebarCollapsed', JSON.stringify(sidebarCollapsed));
  }, [sidebarCollapsed]);

  // Handle page transitions on route change
  useEffect(() => {
    if (location.pathname !== previousPathRef.current) {
      // Start fade out
      setIsPageTransitioning(true);

      // After fade out, update content and fade in
      const timer = setTimeout(() => {
        setDisplayChildren(children);
        previousPathRef.current = location.pathname;
        setIsPageTransitioning(false);
      }, 150);

      return () => clearTimeout(timer);
    } else {
      // Same route, just update children (for state changes within same page)
      setDisplayChildren(children);
    }
  }, [location.pathname, children]);

  const handleDrawerToggle = () => {
    setMobileOpen(!mobileOpen);
  };

  const handleToggleSidebar = () => {
    setSidebarCollapsed(!sidebarCollapsed);
  };

  const handleOpenUserMenu = (event) => setAnchorElUser(event.currentTarget);
  const handleCloseUserMenu = () => setAnchorElUser(null);

  const handleOpenNotifications = (event) => setAnchorElNotifications(event.currentTarget);
  const handleCloseNotifications = () => setAnchorElNotifications(null);

  const handleNotificationClick = (notification) => {
    markAsRead(notification.id);
    handleCloseNotifications();
    if (notification.link) {
      navigate(notification.link);
    }
  };

  const handleLogout = async () => {
    handleCloseUserMenu();
    await logout();
    navigate('/');
  };

  const handleProfile = () => {
    handleCloseUserMenu();
    navigate('/settings');
  };

  const userRole = user?.role || 'guest';
  const drawerWidth = sidebarCollapsed ? DRAWER_WIDTH_COLLAPSED : DRAWER_WIDTH_EXPANDED;

  return (
    <Box sx={{ display: 'flex', minHeight: '100vh' }}>
      {/* App Bar */}
      <AppBar
        position="fixed"
        elevation={0}
        sx={{
          width: { md: `calc(100% - ${drawerWidth}px)` },
          ml: { md: `${drawerWidth}px` },
          bgcolor: '#ffffff',
          borderBottom: '1px solid',
          borderColor: 'divider',
          transition: 'width 0.3s ease, margin-left 0.3s ease',
        }}
      >
        <Toolbar sx={{ justifyContent: 'space-between', gap: 2 }}>
          {/* Left Section */}
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
            {/* Mobile menu button */}
            <IconButton
              color="inherit"
              edge="start"
              onClick={handleDrawerToggle}
              sx={{
                display: { md: 'none' },
                color: 'text.primary',
              }}
            >
              <MenuIcon />
            </IconButton>
          </Box>

          {/* Right Section */}
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            {/* Notifications */}
            <Tooltip title="Notifications">
              <IconButton
                onClick={handleOpenNotifications}
                sx={{
                  color: 'text.secondary',
                  '&:hover': {
                    bgcolor: alpha(theme.palette.primary.main, 0.08),
                  },
                }}
              >
                <Badge
                  badgeContent={unreadCount}
                  color="error"
                  sx={{
                    '& .MuiBadge-badge': {
                      fontSize: '0.65rem',
                      height: 18,
                      minWidth: 18,
                    },
                  }}
                >
                  <NotificationsIcon sx={{ fontSize: 22 }} />
                </Badge>
              </IconButton>
            </Tooltip>

            {/* Notifications Dropdown */}
            <Menu
              anchorEl={anchorElNotifications}
              anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
              keepMounted
              transformOrigin={{ vertical: 'top', horizontal: 'right' }}
              open={Boolean(anchorElNotifications)}
              onClose={handleCloseNotifications}
              PaperProps={{
                elevation: 0,
                sx: {
                  overflow: 'visible',
                  filter: 'drop-shadow(0px 4px 20px rgba(0,0,0,0.08))',
                  mt: 1,
                  borderRadius: 2,
                  minWidth: 320,
                  maxWidth: 360,
                  maxHeight: 400,
                  border: '1px solid',
                  borderColor: 'divider',
                  '&::before': {
                    content: '""',
                    display: 'block',
                    position: 'absolute',
                    top: 0,
                    right: 20,
                    width: 10,
                    height: 10,
                    bgcolor: 'background.paper',
                    transform: 'translateY(-50%) rotate(45deg)',
                    zIndex: 0,
                    borderLeft: '1px solid',
                    borderTop: '1px solid',
                    borderColor: 'divider',
                  },
                },
              }}
            >
              {/* Header */}
              <Box sx={{ px: 2, py: 1.5, borderBottom: '1px solid', borderColor: 'divider' }}>
                <Typography variant="subtitle1" fontWeight={600}>
                  Notifications
                  {unreadCount > 0 && (
                    <Typography component="span" variant="caption" sx={{ ml: 1, color: 'primary.main' }}>
                      ({unreadCount} new)
                    </Typography>
                  )}
                </Typography>
              </Box>

              {/* Notification List */}
              <Box sx={{ maxHeight: 280, overflowY: 'auto' }}>
                {notifications.length === 0 ? (
                  <Box sx={{ py: 4, textAlign: 'center' }}>
                    <NotificationsIcon sx={{ fontSize: 40, color: 'text.disabled', mb: 1 }} />
                    <Typography variant="body2" color="text.secondary">
                      No notifications
                    </Typography>
                  </Box>
                ) : (
                  notifications.map((notification) => (
                    <Tooltip
                      key={notification.id}
                      title={notification.message}
                      placement="left"
                      arrow
                      enterDelay={500}
                    >
                      <MenuItem
                        onClick={() => handleNotificationClick(notification)}
                        sx={{
                          py: 1.5,
                          px: 2,
                          bgcolor: notification.is_read ? 'transparent' : alpha(theme.palette.primary.main, 0.04),
                          '&:hover': {
                            bgcolor: alpha(theme.palette.primary.main, 0.08),
                          },
                        }}
                      >
                        <ListItemIcon sx={{ minWidth: 36 }}>
                          {notification.notification_type === 'new_booking' ? (
                            <BookingIcon sx={{ color: 'primary.main' }} />
                          ) : notification.notification_type === 'booking_cancelled' ? (
                            <CancelIcon sx={{ color: 'error.main' }} />
                          ) : notification.notification_type === 'check_in_today' ? (
                            <CheckInIcon sx={{ color: 'success.main' }} />
                          ) : notification.notification_type === 'check_out_today' ? (
                            <CheckOutIcon sx={{ color: 'warning.main' }} />
                          ) : notification.notification_type === 'payment_received' ? (
                            <PaymentIcon sx={{ color: 'success.main' }} />
                          ) : notification.notification_type === 'user_created' ? (
                            <PersonAddIcon sx={{ color: 'primary.main' }} />
                          ) : notification.notification_type === 'user_deleted' ? (
                            <PersonRemoveIcon sx={{ color: 'error.main' }} />
                          ) : notification.notification_type === 'hotel_created' ? (
                            <HotelAddIcon sx={{ color: 'success.main' }} />
                          ) : notification.notification_type === 'hotel_deleted' ? (
                            <HotelRemoveIcon sx={{ color: 'error.main' }} />
                          ) : (
                            <NotificationsIcon sx={{ color: 'text.secondary' }} />
                          )}
                        </ListItemIcon>
                        <ListItemText
                          primary={notification.title || notification.message}
                          secondary={notification.time_ago || formatRelativeTime(notification.created_at)}
                          primaryTypographyProps={{
                            variant: 'body2',
                            fontWeight: notification.is_read ? 400 : 600,
                            noWrap: true,
                            sx: {
                              maxWidth: 220,
                              overflow: 'hidden',
                              textOverflow: 'ellipsis',
                            },
                          }}
                          secondaryTypographyProps={{
                            variant: 'caption',
                          }}
                        />
                        {!notification.is_read && (
                          <UnreadIcon sx={{ fontSize: 8, color: 'primary.main', ml: 1 }} />
                        )}
                      </MenuItem>
                    </Tooltip>
                  ))
                )}
              </Box>

              {/* Footer */}
              <Box sx={{ borderTop: '1px solid', borderColor: 'divider', px: 1, py: 0.5 }}>
                <Button
                  fullWidth
                  size="small"
                  onClick={() => {
                    handleCloseNotifications();
                    navigate('/settings?tab=1');
                  }}
                  sx={{ textTransform: 'none', fontWeight: 600, py: 0.5 }}
                >
                  View All Notifications
                </Button>
              </Box>
            </Menu>

            {/* Divider */}
            <Divider orientation="vertical" flexItem sx={{ mx: 1, my: 1.5 }} />

            {/* User Menu */}
            <Box
              onClick={handleOpenUserMenu}
              sx={{
                display: 'flex',
                alignItems: 'center',
                gap: 1.5,
                cursor: 'pointer',
                py: 0.5,
                px: 1,
                borderRadius: 2,
                transition: 'all 0.2s ease',
                '&:hover': {
                  bgcolor: alpha(theme.palette.primary.main, 0.08),
                },
              }}
            >
              <Avatar
                sx={{
                  width: 36,
                  height: 36,
                  background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
                  fontSize: '0.875rem',
                  fontWeight: 600,
                }}
              >
                {user?.first_name?.[0]?.toUpperCase() || user?.username?.[0]?.toUpperCase() || 'U'}
              </Avatar>
              <Box sx={{ display: { xs: 'none', sm: 'block' } }}>
                <Typography
                  variant="body2"
                  sx={{
                    fontWeight: 600,
                    color: 'text.primary',
                    lineHeight: 1.2,
                  }}
                >
                  {user?.first_name || user?.username || 'User'}
                </Typography>
                <Typography
                  variant="caption"
                  sx={{
                    color: 'text.secondary',
                    textTransform: 'capitalize',
                    lineHeight: 1,
                  }}
                >
                  {userRole}
                </Typography>
              </Box>
              <ArrowDownIcon
                sx={{
                  fontSize: 18,
                  color: 'text.secondary',
                  display: { xs: 'none', sm: 'block' },
                }}
              />
            </Box>

            <Menu
              anchorEl={anchorElUser}
              anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
              keepMounted
              transformOrigin={{ vertical: 'top', horizontal: 'right' }}
              open={Boolean(anchorElUser)}
              onClose={handleCloseUserMenu}
              PaperProps={{
                elevation: 0,
                sx: {
                  overflow: 'visible',
                  filter: 'drop-shadow(0px 4px 20px rgba(0,0,0,0.08))',
                  mt: 1,
                  borderRadius: 2,
                  minWidth: 200,
                  border: '1px solid',
                  borderColor: 'divider',
                  '&::before': {
                    content: '""',
                    display: 'block',
                    position: 'absolute',
                    top: 0,
                    right: 20,
                    width: 10,
                    height: 10,
                    bgcolor: 'background.paper',
                    transform: 'translateY(-50%) rotate(45deg)',
                    zIndex: 0,
                    borderLeft: '1px solid',
                    borderTop: '1px solid',
                    borderColor: 'divider',
                  },
                },
              }}
            >
              <Box sx={{ px: 2, py: 1.5 }}>
                <Typography variant="subtitle2" fontWeight={600}>
                  {user?.first_name ? `${user.first_name} ${user.last_name || ''}`.trim() : user?.username}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  {user?.email || `${userRole}@hotel.com`}
                </Typography>
              </Box>
              <Divider />
              <MenuItem
                onClick={handleProfile}
                sx={{
                  py: 1.25,
                  px: 2,
                  '&:hover': {
                    bgcolor: alpha(theme.palette.primary.main, 0.08),
                  },
                }}
              >
                <SettingsIcon sx={{ mr: 1.5, fontSize: 20, color: 'text.secondary' }} />
                <Typography variant="body2">Account Settings</Typography>
              </MenuItem>
              <Divider sx={{ my: 0.5 }} />
              <MenuItem
                onClick={handleLogout}
                sx={{
                  py: 1.25,
                  px: 2,
                  color: 'error.main',
                  '&:hover': {
                    bgcolor: alpha(theme.palette.error.main, 0.08),
                  },
                }}
              >
                <LogoutIcon sx={{ mr: 1.5, fontSize: 20 }} />
                <Typography variant="body2" fontWeight={500}>Logout</Typography>
              </MenuItem>
            </Menu>
          </Box>
        </Toolbar>
      </AppBar>

      {/* Sidebar - Mobile */}
      <Sidebar
        open={mobileOpen}
        onClose={handleDrawerToggle}
        variant="temporary"
        collapsed={false}
      />

      {/* Sidebar - Desktop */}
      <Box
        component="nav"
        sx={{
          width: { md: drawerWidth },
          flexShrink: { md: 0 },
          display: { xs: 'none', md: 'block' },
          transition: 'width 0.3s ease',
        }}
      >
        <Sidebar
          open={true}
          variant="permanent"
          collapsed={sidebarCollapsed}
          onToggleCollapse={handleToggleSidebar}
        />
      </Box>

      {/* Main Content */}
      <Box
        component="main"
        sx={{
          flexGrow: 1,
          p: 3,
          width: { md: `calc(100% - ${drawerWidth}px)` },
          bgcolor: '#f8f9fa',
          minHeight: '100vh',
          transition: 'width 0.3s ease',
        }}
      >
        <Toolbar />
        {/* Page Content with Fade Transition */}
        <Box
          sx={{
            opacity: isPageTransitioning ? 0 : 1,
            transform: isPageTransitioning ? 'scale(0.98)' : 'scale(1)',
            transition: 'opacity 0.15s ease-in-out, transform 0.15s ease-in-out',
          }}
        >
          {displayChildren}
        </Box>
      </Box>
    </Box>
  );
};

export default AdminLayout;
