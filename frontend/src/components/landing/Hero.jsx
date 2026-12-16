import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Box,
  Container,
  Typography,
  Paper,
  Button,
  Divider,
  useMediaQuery,
  useTheme,
  IconButton,
  Popover,
  Grow,
  Avatar,
  Menu,
  MenuItem,
  CircularProgress,
  Collapse,
} from '@mui/material';
import {
  Search,
  Add,
  Remove,
  TuneRounded,
  Menu as MenuIcon,
  Language as LanguageIcon,
  LocationOn,
  NearMe,
  Close,
  ArrowBack,
  PersonOutline,
  CardTravel,
} from '@mui/icons-material';
import { Dialog, Slide } from '@mui/material';
import { LocalizationProvider } from '@mui/x-date-pickers/LocalizationProvider';
import { AdapterDayjs } from '@mui/x-date-pickers/AdapterDayjs';
import { MobileDatePicker } from '@mui/x-date-pickers/MobileDatePicker';
import dayjs from 'dayjs';
import { DateRange } from 'react-date-range';
import 'react-date-range/dist/styles.css';
import 'react-date-range/dist/theme/default.css';
import { useAuth } from '../../context/AuthContext';
import hotelService from '../../services/hotelService';

// CSS transitions for hover effects
const springTransition = 'all 0.3s cubic-bezier(0.4, 0, 0.2, 1)';
const fastSpring = 'all 0.2s cubic-bezier(0.4, 0, 0.2, 1)';

// Transition component for mobile search dialog - defined outside to prevent re-creation
const MobileSearchTransition = React.forwardRef(function MobileSearchTransition(props, ref) {
  return <Slide direction="up" ref={ref} {...props} />;
});

const Hero = ({ initialCollapsed = false, initialParams = {}, hideBottomNav = false }) => {
  const theme = useTheme();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { user, isAuthenticated, logout } = useAuth();
  const isMobile = useMediaQuery(theme.breakpoints.down('md'));
  const [isScrolled, setIsScrolled] = useState(false);
  const [isExpanded, setIsExpanded] = useState(!initialCollapsed);
  const [activeField, setActiveField] = useState(null);

  // Get initial values from props or URL params
  const getInitialDate = (key) => {
    const value = initialParams[key] || searchParams.get(key);
    return value ? dayjs(value) : null;
  };

  const getInitialGuests = () => {
    const value = initialParams.guests || searchParams.get('guests');
    return value ? parseInt(value) : null;
  };

  // Search state
  const [checkIn, setCheckIn] = useState(getInitialDate('checkIn'));
  const [checkOut, setCheckOut] = useState(getInitialDate('checkOut'));
  const [guests, setGuests] = useState(getInitialGuests());
  const [selectedLocation, setSelectedLocation] = useState(null);

  // Locations state
  const [locations, setLocations] = useState([]);
  const [loadingLocations, setLoadingLocations] = useState(false);

  // Popover states
  const [dateAnchor, setDateAnchor] = useState(null);
  const [guestAnchor, setGuestAnchor] = useState(null);
  const [locationAnchor, setLocationAnchor] = useState(null);

  // Menu states
  const [anchorElUser, setAnchorElUser] = useState(null);
  const [mobileSearchOpen, setMobileSearchOpen] = useState(false);

  // Refs for search bar fields
  const searchBarRef = useRef(null);
  const dateFieldRef = useRef(null);
  const guestFieldRef = useRef(null);

  // Lock to prevent rapid state changes
  const isAnimating = useRef(false);
  const lastStateChange = useRef(Date.now());
  const ANIMATION_LOCK_MS = 400; // Prevent state changes for 400ms after each change

  // Track manual expansion to prevent scroll-based auto-collapse
  const [manuallyExpanded, setManuallyExpanded] = useState(false);

  // Safe state setter that respects animation lock
  const setExpandedSafe = (value) => {
    const now = Date.now();
    if (now - lastStateChange.current < ANIMATION_LOCK_MS) {
      return; // Ignore if too soon after last change
    }
    if (isExpanded !== value) {
      lastStateChange.current = now;
      setIsExpanded(value);
    }
  };

  useEffect(() => {
    const handleScroll = () => {
      const scrollY = window.scrollY;
      setIsScrolled(scrollY > 10);

      // Collapse when scrolled down enough, but respect manual expansion
      if (scrollY > 80 && !manuallyExpanded) {
        setActiveField(null);
        setIsExpanded(false);
      }

      // Only auto-expand when at the very top on landing page (not initialCollapsed)
      if (!initialCollapsed && scrollY < 10) {
        setIsExpanded(true);
        setManuallyExpanded(false); // Reset manual flag when at top
      }
    };

    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, [initialCollapsed, manuallyExpanded]);

  // Handle manual expand (clicking collapsed bar)
  const handleExpandSearch = () => {
    lastStateChange.current = Date.now();
    setIsExpanded(true);
    setManuallyExpanded(true); // Prevent scroll from auto-collapsing
  };

  // Collapse the search bar (bypasses animation lock for intentional collapses)
  // force: true will collapse regardless of scroll position (used on results page)
  const collapseSearchBar = (force = false) => {
    if (force || window.scrollY > 20) {
      setIsExpanded(false);
      setManuallyExpanded(false);
      setActiveField(null);
    }
  };

  // Click outside to collapse expanded search bar
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (searchBarRef.current && !searchBarRef.current.contains(event.target)) {
        const isPopover = event.target.closest('.MuiPopover-root');
        if (!isPopover && isExpanded) {
          // Force collapse on results page (initialCollapsed), normal collapse on home page
          collapseSearchBar(initialCollapsed);
        }
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [isExpanded, initialCollapsed]);

  // Fetch hotel locations
  useEffect(() => {
    const fetchLocations = async () => {
      setLoadingLocations(true);
      const result = await hotelService.getAll({ is_active: true });
      if (result.success) {
        const data = Array.isArray(result.data)
          ? result.data
          : result.data?.results || [];

        // Extract unique locations from hotels
        const locationMap = new Map();
        data.forEach(hotel => {
          const key = `${hotel.city}-${hotel.country}`;
          if (!locationMap.has(key)) {
            locationMap.set(key, {
              id: hotel.id,
              city: hotel.city,
              country: hotel.country,
              hotelCount: 1,
            });
          } else {
            locationMap.get(key).hotelCount++;
          }
        });
        const locationsList = Array.from(locationMap.values());
        setLocations(locationsList);

        // Set initial location from URL params
        const cityParam = initialParams.city || searchParams.get('city');
        if (cityParam && !selectedLocation) {
          const matchedLocation = locationsList.find(
            loc => loc.city.toLowerCase() === cityParam.toLowerCase()
          );
          if (matchedLocation) {
            setSelectedLocation(matchedLocation);
          }
        }
      }
      setLoadingLocations(false);
    };
    fetchLocations();
  }, []);

  // Update selected location when initialParams.city changes (e.g., after hotel data loads)
  useEffect(() => {
    if (initialParams.city && locations.length > 0 && !selectedLocation) {
      const matchedLocation = locations.find(
        loc => loc.city.toLowerCase() === initialParams.city.toLowerCase()
      );
      if (matchedLocation) {
        setSelectedLocation(matchedLocation);
      }
    }
  }, [initialParams.city, locations]);

  const handleSearch = () => {
    const params = new URLSearchParams();
    if (selectedLocation) params.set('city', selectedLocation.city);
    if (checkIn) params.set('checkIn', checkIn.format('YYYY-MM-DD'));
    if (checkOut) params.set('checkOut', checkOut.format('YYYY-MM-DD'));
    if (guests) params.set('guests', guests.toString());
    collapseSearchBar(true); // Force collapse on search
    navigate(`/guest/rooms?${params.toString()}`);
  };

  const handleFieldClick = (field, event) => {
    setIsExpanded(true);
    setActiveField(field);
    if (field === 'where') {
      setLocationAnchor(searchBarRef.current);
    } else if (field === 'dates') {
      setDateAnchor(event.currentTarget);
    } else if (field === 'guests') {
      setGuestAnchor(event.currentTarget);
    }
  };

  const handleLocationSelect = (location) => {
    setSelectedLocation(location);
    setLocationAnchor(null);
    // Auto-open dates popover if dates not selected
    if (!checkIn || !checkOut) {
      setTimeout(() => {
        setActiveField('dates');
        setDateAnchor(dateFieldRef.current);
      }, 150);
    } else if (!guests) {
      // If dates already selected but no guests, open guests
      setTimeout(() => {
        setActiveField('guests');
        setGuestAnchor(guestFieldRef.current);
      }, 150);
    } else {
      setActiveField(null);
      collapseSearchBar(initialCollapsed); // Force collapse on results page
    }
  };

  // User menu handlers
  const handleOpenUserMenu = (event) => setAnchorElUser(event.currentTarget);
  const handleCloseUserMenu = () => setAnchorElUser(null);
  const handleLogout = async () => {
    handleCloseUserMenu();
    navigate('/');
    await logout();
  };

  // Handle collapsed bar click - expand and open the relevant field
  const handleCollapsedFieldClick = (field, event) => {
    handleExpandSearch();
    // Delay to allow expansion animation before opening popover
    setTimeout(() => {
      setActiveField(field);
      if (field === 'where') {
        setLocationAnchor(searchBarRef.current);
      } else if (field === 'dates') {
        setDateAnchor(dateFieldRef.current);
      } else if (field === 'guests') {
        setGuestAnchor(guestFieldRef.current);
      }
    }, 350);
  };

  // Collapsed Search Bar (Airbnb style)
  const renderCollapsedSearchBar = () => (
    <Paper
      elevation={0}
      sx={{
        display: 'flex',
        alignItems: 'center',
        height: '48px',
        minWidth: '380px',
        borderRadius: '40px',
        border: '1px solid #DDDDDD',
        boxShadow: '0 1px 2px rgba(0,0,0,0.08), 0 4px 12px rgba(0,0,0,0.05)',
        cursor: 'pointer',
        transition: springTransition,
        '&:hover': {
          boxShadow: '0 2px 4px rgba(0,0,0,0.1), 0 8px 16px rgba(0,0,0,0.08)',
        },
        overflow: 'hidden',
      }}
    >
      <Box
        onClick={() => handleCollapsedFieldClick('where')}
        sx={{
          px: 3,
          py: 1.5,
          minWidth: '120px',
          borderRight: '1px solid #DDDDDD',
          '&:hover': { bgcolor: '#F7F7F7' },
          transition: fastSpring,
          textAlign: 'center',
        }}
      >
        <Typography variant="body2" fontWeight={600} color="#222222" noWrap>
          {selectedLocation ? selectedLocation.city : 'Where'}
        </Typography>
      </Box>
      <Box
        onClick={() => handleCollapsedFieldClick('dates')}
        sx={{
          px: 3,
          py: 1.5,
          minWidth: '140px',
          borderRight: '1px solid #DDDDDD',
          '&:hover': { bgcolor: '#F7F7F7' },
          transition: fastSpring,
          textAlign: 'center',
        }}
      >
        <Typography variant="body2" fontWeight={600} color="#222222" noWrap>
          {checkIn && checkOut
            ? `${checkIn.format('MMM D')} - ${checkOut.format('MMM D')}`
            : checkIn
              ? checkIn.format('MMM D')
              : 'When'}
        </Typography>
      </Box>
      <Box
        onClick={() => handleCollapsedFieldClick('guests')}
        sx={{
          px: 3,
          py: 1.5,
          minWidth: '80px',
          flexGrow: 1,
          '&:hover': { bgcolor: '#F7F7F7' },
          transition: fastSpring,
          textAlign: 'center',
        }}
      >
        <Typography variant="body2" fontWeight={600} color="#222222" noWrap>
          {guests > 0 ? `${guests} guest${guests !== 1 ? 's' : ''}` : 'Who'}
        </Typography>
      </Box>
      <Box
        onClick={handleSearch}
        sx={{
          width: 36,
          height: 36,
          borderRadius: '50%',
          bgcolor: '#667eea',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          mr: 1,
          transition: fastSpring,
          '&:hover': { transform: 'scale(1.04)' },
          '&:active': { transform: 'scale(0.96)' },
        }}
      >
        <Search sx={{ fontSize: 16, color: 'white' }} />
      </Box>
    </Paper>
  );

  // Expanded Search Bar (Airbnb style)
  const renderExpandedSearchBar = () => (
    <Box sx={{ width: '100%', maxWidth: '900px', mx: 'auto' }}>
      <Paper
        ref={searchBarRef}
        elevation={0}
        sx={{
          display: 'flex',
          flexDirection: { xs: 'column', md: 'row' },
          alignItems: 'center',
          borderRadius: { xs: '24px', md: '40px' },
          border: '1px solid #DDDDDD',
          boxShadow: '0 1px 2px rgba(0,0,0,0.08), 0 4px 12px rgba(0,0,0,0.05)',
          bgcolor: '#FFFFFF',
          overflow: 'hidden',
          transition: springTransition,
          '&:hover': {
            boxShadow: '0 2px 4px rgba(0,0,0,0.1), 0 8px 16px rgba(0,0,0,0.08)',
          },
        }}
      >
        {/* Where */}
        <Box
          onClick={(e) => handleFieldClick('where', e)}
          sx={{
            flex: 1.2,
            px: { xs: 3, md: 4 },
            py: { xs: 1.5, md: 2 },
            width: { xs: '100%', md: 'auto' },
            textAlign: 'left',
            borderRadius: { xs: '24px', md: '40px' },
            cursor: 'pointer',
            transition: fastSpring,
            bgcolor: activeField === 'where' ? '#EBEBEB' : 'transparent',
            '&:hover': { bgcolor: activeField === 'where' ? '#EBEBEB' : '#F7F7F7' },
          }}
          onMouseEnter={() => setActiveField('where')}
          onMouseLeave={() => !locationAnchor && setActiveField(null)}
        >
          <Typography
            variant="caption"
            display="block"
            sx={{ color: '#222222', fontWeight: 600, fontSize: '12px', letterSpacing: '0.04em' }}
          >
            Where
          </Typography>
          <Typography
            variant="body2"
            sx={{ color: selectedLocation ? '#222222' : '#717171', fontSize: '14px', mt: 0.25 }}
            noWrap
          >
            {selectedLocation ? `${selectedLocation.city}, ${selectedLocation.country}` : 'Search destinations'}
          </Typography>
        </Box>

        <Divider
          orientation={isMobile ? 'horizontal' : 'vertical'}
          flexItem
          sx={{ height: { md: '32px' }, alignSelf: 'center', borderColor: '#DDDDDD' }}
        />

        {/* When */}
        <Box
          ref={dateFieldRef}
          onClick={(e) => handleFieldClick('dates', e)}
          sx={{
            flex: 1.5,
            px: { xs: 3, md: 3 },
            py: { xs: 1.5, md: 2 },
            width: { xs: '100%', md: 'auto' },
            textAlign: 'left',
            borderRadius: { xs: '24px', md: '40px' },
            cursor: 'pointer',
            transition: fastSpring,
            bgcolor: activeField === 'dates' ? '#EBEBEB' : 'transparent',
            '&:hover': { bgcolor: activeField === 'dates' ? '#EBEBEB' : '#F7F7F7' },
          }}
          onMouseEnter={() => setActiveField('dates')}
          onMouseLeave={() => setActiveField(null)}
        >
          <Typography
            variant="caption"
            display="block"
            sx={{ color: '#222222', fontWeight: 600, fontSize: '12px', letterSpacing: '0.04em' }}
          >
            When
          </Typography>
          <Typography
            variant="body2"
            sx={{ color: checkIn ? '#222222' : '#717171', fontSize: '14px', mt: 0.25 }}
            noWrap
          >
            {checkIn && checkOut
              ? `${checkIn.format('MMM D')} - ${checkOut.format('MMM D')}`
              : checkIn
                ? `${checkIn.format('MMM D')} - Check out`
                : 'Add dates'}
          </Typography>
        </Box>

        <Divider
          orientation={isMobile ? 'horizontal' : 'vertical'}
          flexItem
          sx={{ height: { md: '32px' }, alignSelf: 'center', borderColor: '#DDDDDD' }}
        />

        {/* Who */}
        <Box
          ref={guestFieldRef}
          sx={{
            flex: 1.2,
            display: 'flex',
            width: { xs: '100%', md: 'auto' },
            alignItems: 'center',
            pl: { xs: 3, md: 3 },
            pr: { xs: 1.5, md: 1.5 },
            py: { xs: 1, md: 1 },
            borderRadius: { xs: '24px', md: '40px' },
            bgcolor: activeField === 'guests' ? '#EBEBEB' : 'transparent',
            transition: fastSpring,
            '&:hover': { bgcolor: activeField === 'guests' ? '#EBEBEB' : '#F7F7F7' },
          }}
          onMouseEnter={() => setActiveField('guests')}
          onMouseLeave={() => setActiveField(null)}
        >
          <Box
            onClick={(e) => handleFieldClick('guests', e)}
            sx={{ flexGrow: 1, textAlign: 'left', cursor: 'pointer', py: 1 }}
          >
            <Typography
              variant="caption"
              display="block"
              sx={{ color: '#222222', fontWeight: 600, fontSize: '12px', letterSpacing: '0.04em' }}
            >
              Who
            </Typography>
            <Typography
              variant="body2"
              sx={{ color: guests ? '#222222' : '#717171', fontSize: '14px', mt: 0.25 }}
              noWrap
            >
              {guests ? `${guests} guest${guests !== 1 ? 's' : ''}` : 'Add guests'}
            </Typography>
          </Box>

          <IconButton
            onClick={handleSearch}
            sx={{
              width: '48px',
              height: '48px',
              bgcolor: '#667eea',
              color: 'white',
              transition: springTransition,
              '&:hover': { bgcolor: '#5a6fd6', transform: 'scale(1.04)' },
              '&:active': { transform: 'scale(0.96)' },
            }}
          >
            <Search sx={{ fontSize: 20 }} />
          </IconButton>
        </Box>
      </Paper>

      {/* Date Popover */}
      <Popover
        open={Boolean(dateAnchor)}
        anchorEl={dateAnchor}
        onClose={() => setDateAnchor(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
        transformOrigin={{ vertical: 'top', horizontal: 'center' }}
        PaperProps={{
          sx: {
            borderRadius: '24px',
            mt: 2,
            boxShadow: '0 8px 28px rgba(0,0,0,0.28)',
            border: 'none',
            overflow: 'hidden',
            '& .rdrCalendarWrapper': {
              fontSize: '14px',
            },
            '& .rdrDateDisplayWrapper': {
              display: 'none',
            },
            '& .rdrMonthAndYearWrapper': {
              paddingTop: '10px',
            },
            '& .rdrMonth': {
              padding: '0 16px 16px',
            },
            '& .rdrDay': {
              height: '40px',
              lineHeight: '40px',
            },
            '& .rdrDayNumber': {
              position: 'absolute',
              top: 0,
              bottom: 0,
              left: 0,
              right: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            },
            '& .rdrDayNumber span': {
              color: '#222222',
            },
            '& .rdrDayToday .rdrDayNumber span:after': {
              background: '#667eea',
            },
            // Circular start/end selection markers
            '& .rdrStartEdge, & .rdrEndEdge': {
              background: '#222222 !important',
              borderRadius: '50% !important',
              top: '50% !important',
              left: '50% !important',
              right: 'auto !important',
              bottom: 'auto !important',
              width: '36px !important',
              height: '36px !important',
              transform: 'translate(-50%, -50%) !important',
            },
            // Hide passive/overflow dates from adjacent months
            '& .rdrDayPassive': {
              visibility: 'hidden',
              pointerEvents: 'none',
            },
            // Hide the default selection display that causes duplication
            '& .rdrDayStartOfMonth .rdrInRange, & .rdrDayStartOfWeek .rdrInRange': {
              borderTopLeftRadius: '0',
              borderBottomLeftRadius: '0',
            },
            '& .rdrDayEndOfMonth .rdrInRange, & .rdrDayEndOfWeek .rdrInRange': {
              borderTopRightRadius: '0',
              borderBottomRightRadius: '0',
            },
            // White text for selected start/end dates
            '& .rdrDay:has(.rdrStartEdge) .rdrDayNumber span, & .rdrDay:has(.rdrEndEdge) .rdrDayNumber span': {
              color: '#FFFFFF !important',
              fontWeight: 600,
            },
            // In-range background
            '& .rdrInRange': {
              background: '#F7F7F7 !important',
            },
            // Black text for in-range dates
            '& .rdrDay:has(.rdrInRange) .rdrDayNumber span': {
              color: '#222222 !important',
            },
            '& .rdrDayInPreview .rdrDayNumber span': {
              color: '#222222 !important',
            },
            '& .rdrDayStartPreview, & .rdrDayInPreview, & .rdrDayEndPreview': {
              borderColor: '#222222',
            },
            '& .rdrDayDisabled': {
              backgroundColor: 'transparent',
            },
            '& .rdrDayDisabled .rdrDayNumber span': {
              color: '#DDDDDD',
            },
            // Hide duplicate selection previews
            '& .rdrSelected': {
              display: 'none !important',
            },
          },
        }}
        TransitionComponent={Grow}
      >
        <Box sx={{ display: 'flex', flexDirection: 'column' }}>
          <DateRange
            ranges={[{
              startDate: checkIn ? checkIn.toDate() : new Date(),
              endDate: checkOut ? checkOut.toDate() : checkIn ? checkIn.toDate() : new Date(),
              key: 'selection',
            }]}
            onChange={(item) => {
              setCheckIn(dayjs(item.selection.startDate));
              setCheckOut(dayjs(item.selection.endDate));
            }}
            months={2}
            direction="horizontal"
            minDate={new Date()}
            rangeColors={['#F7F7F7']}
            color="#222222"
            showDateDisplay={false}
          />
          <Box sx={{ display: 'flex', justifyContent: 'flex-end', p: 2, borderTop: '1px solid #EBEBEB' }}>
            <Button
              variant="text"
              sx={{
                color: '#222222',
                fontWeight: 600,
                textDecoration: 'underline',
                textTransform: 'none',
                mr: 2
              }}
              onClick={() => { setCheckIn(null); setCheckOut(null); }}
            >
              Clear dates
            </Button>
            <Button
              variant="contained"
              sx={{
                borderRadius: '8px',
                bgcolor: '#222222',
                textTransform: 'none',
                fontWeight: 600,
                px: 3,
                '&:hover': { bgcolor: '#000000' },
              }}
              onClick={() => {
                setDateAnchor(null);
                // Auto-open guests popover if not selected
                if (!guests) {
                  setTimeout(() => {
                    setActiveField('guests');
                    setGuestAnchor(guestFieldRef.current);
                  }, 150);
                } else {
                  setActiveField(null);
                  collapseSearchBar(initialCollapsed); // Force collapse on results page
                }
              }}
            >
              Done
            </Button>
          </Box>
        </Box>
      </Popover>

      {/* Guests Popover */}
      <Popover
        open={Boolean(guestAnchor)}
        anchorEl={guestAnchor}
        onClose={() => setGuestAnchor(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
        transformOrigin={{ vertical: 'top', horizontal: 'center' }}
        PaperProps={{
          sx: {
            p: 3,
            borderRadius: '16px',
            mt: 1.5,
            minWidth: 280,
            boxShadow: '0 4px 32px rgba(0,0,0,0.12)',
            border: '1px solid #EBEBEB',
          },
        }}
        TransitionComponent={Grow}
      >
        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <Box>
            <Typography fontWeight={600} color="#222222">Guests</Typography>
            <Typography variant="body2" color="#717171">How many guests?</Typography>
          </Box>
          <Box
            sx={{
              display: 'flex',
              alignItems: 'center',
              gap: 1.5,
              border: '1px solid #DDDDDD',
              borderRadius: '24px',
              px: 1,
              py: 0.5,
            }}
          >
            <IconButton
              size="small"
              onClick={() => setGuests(Math.max(1, (guests || 1) - 1))}
              disabled={!guests || guests <= 1}
              sx={{
                border: '1px solid',
                borderColor: !guests || guests <= 1 ? '#EBEBEB' : '#DDDDDD',
                color: !guests || guests <= 1 ? '#EBEBEB' : '#222222',
                width: 32,
                height: 32,
                transition: fastSpring,
                '&:hover': { borderColor: '#222222', bgcolor: 'transparent' },
              }}
            >
              <Remove sx={{ fontSize: 16 }} />
            </IconButton>
            <Typography sx={{ minWidth: 24, textAlign: 'center', fontWeight: 600, color: '#222222' }}>
              {guests || 0}
            </Typography>
            <IconButton
              size="small"
              onClick={() => setGuests(Math.min(10, (guests || 0) + 1))}
              disabled={guests >= 10}
              sx={{
                border: '1px solid',
                borderColor: guests >= 10 ? '#EBEBEB' : '#DDDDDD',
                color: guests >= 10 ? '#EBEBEB' : '#222222',
                width: 32,
                height: 32,
                transition: fastSpring,
                '&:hover': { borderColor: '#222222', bgcolor: 'transparent' },
              }}
            >
              <Add sx={{ fontSize: 16 }} />
            </IconButton>
          </Box>
        </Box>
        <Button
          fullWidth
          variant="contained"
          sx={{
            mt: 3,
            borderRadius: '12px',
            bgcolor: '#222222',
            textTransform: 'none',
            fontWeight: 600,
            py: 1.25,
            '&:hover': { bgcolor: '#000000' },
          }}
          onClick={() => {
            setGuestAnchor(null);
            setActiveField(null);
            collapseSearchBar(initialCollapsed); // Force collapse on results page
          }}
        >
          Done
        </Button>
      </Popover>
    </Box>
  );

  // Mobile Search Bar (Compact Pill - Airbnb style centered)
  const renderMobileSearchBar = () => (
    <Paper
      onClick={() => setMobileSearchOpen(true)}
      elevation={0}
      sx={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 1.5,
        height: '56px',
        borderRadius: '32px',
        border: '1px solid #DDDDDD',
        boxShadow: '0 3px 12px rgba(0,0,0,0.08)',
        px: 3,
        mx: 2,
        width: '100%',
        maxWidth: '500px',
        bgcolor: '#FFFFFF',
        cursor: 'pointer',
        transition: fastSpring,
        '&:active': {
          transform: 'scale(0.98)',
        },
      }}
    >
      <Search sx={{ fontSize: 20, color: '#222222' }} />
      <Typography
        variant="body2"
        fontWeight={600}
        color="#222222"
        sx={{ letterSpacing: '-0.01em' }}
      >
        Start your search
      </Typography>
    </Paper>
  );

  // Mobile Search Overlay (Full Screen Wizard)
  const renderMobileSearchOverlay = () => (
    <Dialog
      fullScreen
      open={mobileSearchOpen}
      onClose={() => setMobileSearchOpen(false)}
      TransitionComponent={MobileSearchTransition}
    >
      {/* Header */}
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          p: 2,
          borderBottom: '1px solid #F7F7F7',
          gap: 2,
        }}
      >
        <IconButton
          edge="start"
          onClick={() => setMobileSearchOpen(false)}
          sx={{
            bgcolor: '#F7F7F7',
            '&:hover': { bgcolor: '#EBEBEB' },
          }}
        >
          <Close sx={{ fontSize: 20 }} />
        </IconButton>
        <Typography variant="h6" fontWeight={700} sx={{ flex: 1, textAlign: 'center', mr: 5 }}>
          Stays
        </Typography>
      </Box>

      <Box sx={{ p: 2, display: 'flex', flexDirection: 'column', gap: 2, overflowY: 'auto', pb: 10 }}>
        {/* Where Section */}
        <Paper
          elevation={0}
          sx={{
            p: 3,
            borderRadius: '24px',
            border: '1px solid',
            borderColor: activeField === 'where' ? '#222222' : '#EBEBEB',
            boxShadow: activeField === 'where' ? '0 6px 16px rgba(0,0,0,0.08)' : 'none',
          }}
          onClick={() => setActiveField('where')}
        >
          <Typography variant="caption" fontWeight={800} color="#222222" sx={{ fontSize: '14px', mb: 1, display: 'block' }}>
            Where to?
          </Typography>
          <Box
            sx={{
              display: 'flex',
              alignItems: 'center',
              gap: 1.5,
              border: '1px solid #B0B0B0',
              borderRadius: '12px',
              p: 1.5,
            }}
          >
            <Search sx={{ color: '#222222' }} />
            <Typography variant="body1" color={selectedLocation ? '#222222' : '#717171'}>
              {selectedLocation ? `${selectedLocation.city}, ${selectedLocation.country}` : 'Wait, I\'m flexible'}
            </Typography>
          </Box>

          {/* Expanded Where Content (Suggested Destinations) */}
          <Collapse in={activeField === 'where'} timeout={200}>
            <Box sx={{ mt: 3 }}>
              <Typography variant="caption" fontWeight={700} color="#717171" sx={{ mb: 1, display: 'block' }}>
                SUGGESTED DESTINATIONS
              </Typography>
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
                <Box
                  onClick={(e) => { e.stopPropagation(); setSelectedLocation(null); setActiveField('dates'); }}
                  sx={{ display: 'flex', alignItems: 'center', gap: 2, p: 1, borderRadius: '8px', '&:active': { bgcolor: '#F7F7F7' } }}
                >
                  <Box sx={{ p: 1, bgcolor: '#F7F7F7', borderRadius: '8px' }}><NearMe sx={{ color: '#667eea' }} /></Box>
                  <Typography fontWeight={600}>I'm flexible</Typography>
                </Box>
                {locations.slice(0, 3).map((loc) => (
                  <Box
                    key={loc.id}
                    onClick={(e) => { e.stopPropagation(); setSelectedLocation(loc); setActiveField('dates'); }}
                    sx={{ display: 'flex', alignItems: 'center', gap: 2, p: 1, borderRadius: '8px', '&:active': { bgcolor: '#F7F7F7' } }}
                  >
                    <Box sx={{ p: 1, bgcolor: '#F7F7F7', borderRadius: '8px' }}><LocationOn sx={{ color: '#717171' }} /></Box>
                    <Typography fontWeight={600}>{loc.city}, {loc.country}</Typography>
                  </Box>
                ))}
              </Box>
            </Box>
          </Collapse>
        </Paper>

        {/* When Section */}
        <Paper
          elevation={0}
          sx={{
            p: 3,
            borderRadius: '24px',
            border: '1px solid',
            borderColor: activeField === 'dates' ? '#222222' : '#EBEBEB',
            boxShadow: activeField === 'dates' ? '0 6px 16px rgba(0,0,0,0.08)' : 'none',
          }}
          onClick={() => setActiveField('dates')}
        >
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Typography variant="caption" fontWeight={800} color="#222222" sx={{ fontSize: '14px' }}>
              {activeField === 'dates' ? 'Select dates' : "When's your trip?"}
            </Typography>
            <Typography variant="body2" fontWeight={600} color="#222222">
              {checkIn ? (checkOut ? `${checkIn.format('MMM D')} - ${checkOut.format('MMM D')}` : checkIn.format('MMM D')) : 'Add dates'}
            </Typography>
          </Box>

          <Collapse in={activeField === 'dates'} timeout={200}>
            <Box sx={{ mt: 3, display: 'flex', flexDirection: 'column', gap: 2 }}>
              {/* Check-in Date Picker */}
              <Box>
                <Typography variant="caption" fontWeight={600} color="#717171" sx={{ mb: 1, display: 'block' }}>
                  CHECK-IN
                </Typography>
                <MobileDatePicker
                  value={checkIn}
                  onChange={(newValue) => {
                    setCheckIn(newValue);
                    // If check-out is before new check-in, clear it
                    if (checkOut && newValue && checkOut.isBefore(newValue)) {
                      setCheckOut(null);
                    }
                  }}
                  minDate={dayjs()}
                  slotProps={{
                    textField: {
                      fullWidth: true,
                      placeholder: 'Select date',
                      sx: {
                        '& .MuiOutlinedInput-root': {
                          borderRadius: '12px',
                          bgcolor: '#FFFFFF',
                          '& fieldset': { borderColor: '#DDDDDD' },
                          '&:hover fieldset': { borderColor: '#222222' },
                          '&.Mui-focused fieldset': { borderColor: '#222222' },
                        },
                        '& .MuiInputBase-input': {
                          py: 1.5,
                          fontWeight: 500,
                        },
                      },
                    },
                  }}
                />
              </Box>

              {/* Check-out Date Picker */}
              <Box>
                <Typography variant="caption" fontWeight={600} color="#717171" sx={{ mb: 1, display: 'block' }}>
                  CHECK-OUT
                </Typography>
                <MobileDatePicker
                  value={checkOut}
                  onChange={(newValue) => {
                    setCheckOut(newValue);
                    // Auto-advance to guests when check-out is selected
                    if (newValue && checkIn) {
                      setActiveField('guests');
                    }
                  }}
                  minDate={checkIn ? checkIn.add(1, 'day') : dayjs().add(1, 'day')}
                  slotProps={{
                    textField: {
                      fullWidth: true,
                      placeholder: 'Select date',
                      sx: {
                        '& .MuiOutlinedInput-root': {
                          borderRadius: '12px',
                          bgcolor: '#FFFFFF',
                          '& fieldset': { borderColor: '#DDDDDD' },
                          '&:hover fieldset': { borderColor: '#222222' },
                          '&.Mui-focused fieldset': { borderColor: '#222222' },
                        },
                        '& .MuiInputBase-input': {
                          py: 1.5,
                          fontWeight: 500,
                        },
                      },
                    },
                  }}
                />
              </Box>
            </Box>
          </Collapse>
        </Paper>

        {/* Who Section */}
        <Paper
          elevation={0}
          sx={{
            p: 3,
            borderRadius: '24px',
            border: '1px solid',
            borderColor: activeField === 'guests' ? '#222222' : '#EBEBEB',
            boxShadow: activeField === 'guests' ? '0 6px 16px rgba(0,0,0,0.08)' : 'none',
          }}
          onClick={() => setActiveField('guests')}
        >
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Typography variant="caption" fontWeight={800} color="#222222" sx={{ fontSize: '14px' }}>
              Who's coming?
            </Typography>
            <Typography variant="body2" fontWeight={600} color="#222222">
              {guests ? `${guests} guest${guests !== 1 ? 's' : ''}` : 'Add guests'}
            </Typography>
          </Box>

          <Collapse in={activeField === 'guests'} timeout={200}>
            <Box sx={{ mt: 3, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <Box>
                <Typography fontWeight={600}>Adults</Typography>
                <Typography variant="caption" color="#717171">Ages 13 or above</Typography>
              </Box>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                <IconButton
                  onClick={(e) => { e.stopPropagation(); setGuests(Math.max(1, (guests || 1) - 1)); }}
                  disabled={!guests || guests <= 1}
                  sx={{ border: '1px solid #DDDDDD' }}
                >
                  <Remove />
                </IconButton>
                <Typography fontWeight={600}>{guests || 0}</Typography>
                <IconButton
                  onClick={(e) => { e.stopPropagation(); setGuests(Math.min(10, (guests || 0) + 1)); }}
                  sx={{ border: '1px solid #DDDDDD' }}
                >
                  <Add />
                </IconButton>
              </Box>
            </Box>
          </Collapse>
        </Paper>
      </Box>

      {/* Footer */}
      <Paper
        elevation={0}
        sx={{
          position: 'fixed',
          bottom: 0,
          left: 0,
          right: 0,
          p: 2,
          borderTop: '1px solid #EBEBEB',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          bgcolor: '#faf8ff',
          zIndex: 10
        }}
      >
        <Button
          variant="text"
          sx={{ fontWeight: 600, color: '#222222', textDecoration: 'underline', textTransform: 'none' }}
          onClick={() => {
            setCheckIn(null);
            setCheckOut(null);
            setSelectedLocation(null);
            setGuests(null);
          }}
        >
          Clear all
        </Button>
        <Button
          variant="contained"
          onClick={() => { setMobileSearchOpen(false); handleSearch(); }}
          startIcon={<Search />}
          sx={{
            bgcolor: '#667eea',
            color: 'white',
            fontWeight: 600,
            textTransform: 'none',
            px: 3,
            py: 1.5,
            borderRadius: '12px',
            fontSize: '16px',
            '&:hover': { bgcolor: '#5a6fd6' }
          }}
        >
          Search
        </Button>
      </Paper>
    </Dialog>
  );

  return (
    <LocalizationProvider dateAdapter={AdapterDayjs}>
      <Box
        sx={{
          position: 'sticky',
          top: 0,
          zIndex: 100,
          bgcolor: '#faf8ff',
          borderBottom: '1px solid #EBEBEB',
        }}
      >
        <Container maxWidth={false} sx={{ px: { xs: 3, sm: 4, md: 6, lg: 12, xl: 14 }, py: 1 }}>
          {/* Top Row - Logo and Menu (fixed height) */}
          <Box
            sx={{
              display: { xs: 'none', md: 'flex' },
              alignItems: 'center',
              justifyContent: 'space-between',
              py: 2.5,
              minHeight: isExpanded ? 'auto' : '72px',
            }}
          >
            {/* Logo - Left side */}
            <Box
              sx={{
                display: 'flex',
                alignItems: 'center',
                gap: 1,
                cursor: 'pointer',
              }}
              onClick={() => navigate('/')}
            >
              <Box
                component="img"
                src="/logo.png"
                alt="LuxeStayHotels"
                sx={{ width: 100, height: 60, borderRadius: '10px' }}
              />
            </Box>

            {/* Center - Collapsed search bar when scrolled */}
            <Box
              sx={{
                position: 'absolute',
                left: '50%',
                transform: 'translateX(-50%)',
                opacity: isExpanded ? 0 : 1,
                visibility: isExpanded ? 'hidden' : 'visible',
                transition: 'opacity 0.2s ease, visibility 0.2s ease',
                pointerEvents: isExpanded ? 'none' : 'auto',
              }}
            >
              {renderCollapsedSearchBar()}
            </Box>

            {/* Right side - User Menu */}
            <Box
              sx={{
                display: 'flex',
                alignItems: 'center',
                gap: 1,
              }}
            >
              {/* Home Icon */}
              <IconButton size="small" onClick={() => navigate('/')}>
                <LanguageIcon sx={{ fontSize: 20, color: '#222222' }} />
              </IconButton>

              {/* User Menu Button (Airbnb style) */}
              <Box
                onClick={isAuthenticated ? handleOpenUserMenu : () => navigate('/login')}
                sx={{
                  border: '1px solid #DDDDDD',
                  borderRadius: '24px',
                  p: '5px',
                  pl: '12px',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 1.5,
                  cursor: 'pointer',
                  transition: fastSpring,
                  '&:hover': {
                    boxShadow: '0 2px 4px rgba(0,0,0,0.1)',
                  },
                }}
              >
                <MenuIcon sx={{ fontSize: 16, color: '#717171' }} />
                <Avatar
                  sx={{
                    width: 38,
                    height: 38,
                    bgcolor: '#717171',
                    fontSize: '15px',
                    fontWeight: 600,
                  }}
                  src={user?.profile_picture ? (
                    user.profile_picture.startsWith('http')
                      ? user.profile_picture
                      : `http://localhost:8000${user.profile_picture}`
                  ) : undefined}
                >
                  {user ? (user.first_name?.[0] || user.username[0]).toUpperCase() : null}
                </Avatar>
              </Box>

              {/* User Dropdown Menu */}
              <Menu
                sx={{ mt: '45px' }}
                anchorEl={anchorElUser}
                anchorOrigin={{ vertical: 'top', horizontal: 'right' }}
                keepMounted
                transformOrigin={{ vertical: 'top', horizontal: 'right' }}
                open={Boolean(anchorElUser)}
                onClose={handleCloseUserMenu}
                PaperProps={{
                  elevation: 0,
                  sx: {
                    overflow: 'visible',
                    filter: 'drop-shadow(0px 2px 8px rgba(0,0,0,0.15))',
                    mt: 1.5,
                    borderRadius: '12px',
                    minWidth: 240,
                    border: '1px solid #EBEBEB',
                  },
                }}
              >
                <Box sx={{ px: 2, py: 1.5 }}>
                  <Typography variant="body2" fontWeight={600} color="#222222">
                    {isAuthenticated ? `Hi, ${user?.first_name || user?.username}` : 'Welcome'}
                  </Typography>
                  {isAuthenticated && (
                    <Typography variant="caption" color="#717171">
                      {user?.email}
                    </Typography>
                  )}
                </Box>
                <Divider />
                <MenuItem
                  onClick={() => { handleCloseUserMenu(); navigate('/guest/rooms'); }}
                  sx={{ py: 1.5, fontSize: '14px' }}
                >
                  Browse Rooms
                </MenuItem>
                <MenuItem
                  onClick={() => { handleCloseUserMenu(); navigate('/guest/my-bookings'); }}
                  sx={{ py: 1.5, fontSize: '14px' }}
                >
                  My Bookings
                </MenuItem>
                <MenuItem
                  onClick={() => { handleCloseUserMenu(); navigate('/guest/room-service'); }}
                  sx={{ py: 1.5, fontSize: '14px' }}
                >
                  Room Service
                </MenuItem>
                <MenuItem
                  onClick={() => { handleCloseUserMenu(); navigate('/guest/services'); }}
                  sx={{ py: 1.5, fontSize: '14px' }}
                >
                  Extra Services
                </MenuItem>
                <MenuItem
                  onClick={() => { handleCloseUserMenu(); navigate('/guest/profile'); }}
                  sx={{ py: 1.5, fontSize: '14px' }}
                >
                  Account Settings
                </MenuItem>
                <Divider />
                <MenuItem
                  onClick={handleLogout}
                  sx={{ py: 1.5, fontSize: '14px', color: '#717171' }}
                >
                  Log out
                </MenuItem>
              </Menu>
            </Box>
          </Box>

          {/* Second Row - Expanded Search Bar (desktop only) */}
          {!isMobile && (
            <Box
              sx={{
                display: 'flex',
                justifyContent: 'center',
                pb: isExpanded ? '20px' : 0,
                maxHeight: isExpanded ? '200px' : 0,
                opacity: isExpanded ? 1 : 0,
                overflow: 'hidden',
                transition: 'all 0.3s cubic-bezier(0.4, 0, 0.2, 1)',
              }}
            >
              {renderExpandedSearchBar()}
            </Box>
          )}

          {/* Mobile Search Bar */}
          {isMobile && (
            <Box
              sx={{
                py: 2,
                display: 'flex',
                justifyContent: 'center',
              }}
            >
              {renderMobileSearchBar()}
            </Box>
          )}
        </Container>
      </Box>

      {/* Location Popover */}
      <Popover
        open={Boolean(locationAnchor)}
        anchorEl={locationAnchor}
        onClose={() => {
          setLocationAnchor(null);
          setActiveField(null);
        }}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
        transformOrigin={{ vertical: 'top', horizontal: 'left' }}
        PaperProps={{
          sx: {
            borderRadius: '16px',
            mt: 1.5,
            minWidth: 400,
            maxWidth: 450,
            boxShadow: '0 4px 32px rgba(0,0,0,0.12)',
            border: '1px solid #EBEBEB',
            overflow: 'hidden',
          },
        }}
        TransitionComponent={Grow}
      >
        <Box sx={{ p: 2.5 }}>
          <Typography
            sx={{
              fontSize: '12px',
              fontWeight: 700,
              color: '#222222',
              letterSpacing: '0.04em',
              mb: 2,
            }}
          >
            SUGGESTED DESTINATIONS
          </Typography>

          {loadingLocations ? (
            <Box sx={{ display: 'flex', justifyContent: 'center', py: 4 }}>
              <CircularProgress size={32} sx={{ color: '#667eea' }} />
            </Box>
          ) : locations.length === 0 ? (
            <Typography sx={{ color: '#717171', fontSize: '14px', py: 2 }}>
              No destinations available
            </Typography>
          ) : (
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.5 }}>
              {/* Flexible search option */}
              <Box
                onClick={() => {
                  setSelectedLocation(null);
                  setLocationAnchor(null);
                  // Auto-open dates popover if dates not selected
                  if (!checkIn || !checkOut) {
                    setTimeout(() => {
                      setActiveField('dates');
                      setDateAnchor(dateFieldRef.current);
                    }, 150);
                  } else if (!guests) {
                    setTimeout(() => {
                      setActiveField('guests');
                      setGuestAnchor(guestFieldRef.current);
                    }, 150);
                  } else {
                    setActiveField(null);
                    collapseSearchBar(initialCollapsed); // Force collapse on results page
                  }
                }}
                sx={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 2,
                  p: 1.5,
                  borderRadius: '12px',
                  cursor: 'pointer',
                  transition: fastSpring,
                  '&:hover': { bgcolor: '#F7F7F7' },
                }}
              >
                <Box
                  sx={{
                    width: 48,
                    height: 48,
                    borderRadius: '12px',
                    bgcolor: '#F7F7F7',
                    border: '1px solid #EBEBEB',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <NearMe sx={{ fontSize: 24, color: '#667eea' }} />
                </Box>
                <Box>
                  <Typography sx={{ fontWeight: 600, fontSize: '15px', color: '#222222' }}>
                    I'm flexible
                  </Typography>
                  <Typography sx={{ fontSize: '13px', color: '#717171' }}>
                    Search all destinations
                  </Typography>
                </Box>
              </Box>

              {/* Location options */}
              {locations.map((location) => (
                <Box
                  key={`${location.city}-${location.country}`}
                  onClick={() => handleLocationSelect(location)}
                  sx={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 2,
                    p: 1.5,
                    borderRadius: '12px',
                    cursor: 'pointer',
                    transition: fastSpring,
                    bgcolor: selectedLocation?.city === location.city ? '#F7F7F7' : 'transparent',
                    '&:hover': { bgcolor: '#F7F7F7' },
                  }}
                >
                  <Box
                    sx={{
                      width: 48,
                      height: 48,
                      borderRadius: '12px',
                      bgcolor: '#F7F7F7',
                      border: '1px solid #EBEBEB',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    <LocationOn sx={{ fontSize: 24, color: '#717171' }} />
                  </Box>
                  <Box>
                    <Typography sx={{ fontWeight: 600, fontSize: '15px', color: '#222222' }}>
                      {location.city}
                    </Typography>
                    <Typography sx={{ fontSize: '13px', color: '#717171' }}>
                      {location.country} · {location.hotelCount} {location.hotelCount === 1 ? 'property' : 'properties'}
                    </Typography>
                  </Box>
                </Box>
              ))}
            </Box>
          )}
        </Box>
      </Popover>
      {renderMobileSearchOverlay()}

      {/* Mobile Bottom Navigation Bar */}
      {isMobile && !hideBottomNav && (
        <Paper
          elevation={0}
          sx={{
            position: 'fixed',
            bottom: 0,
            left: 0,
            right: 0,
            zIndex: 1000,
            borderTop: '1px solid #EBEBEB',
            bgcolor: '#FFFFFF',
            py: 1,
            px: 2,
          }}
        >
          <Box
            sx={{
              display: 'flex',
              justifyContent: 'space-around',
              alignItems: 'center',
            }}
          >
            {/* Explore */}
            <Box
              onClick={() => navigate('/')}
              sx={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 0.5,
                cursor: 'pointer',
                py: 0.5,
              }}
            >
              <Search sx={{ fontSize: 24, color: '#667eea' }} />
              <Typography sx={{ fontSize: '10px', fontWeight: 600, color: '#667eea' }}>
                Explore
              </Typography>
            </Box>

            {/* Bookings */}
            <Box
              onClick={() => navigate(isAuthenticated ? '/guest/my-bookings' : '/login')}
              sx={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 0.5,
                cursor: 'pointer',
                py: 0.5,
              }}
            >
              <CardTravel sx={{ fontSize: 24, color: '#717171' }} />
              <Typography sx={{ fontSize: '10px', fontWeight: 500, color: '#717171' }}>
                Bookings
              </Typography>
            </Box>

            {/* Log in / Profile */}
            <Box
              onClick={() => navigate(isAuthenticated ? '/guest/profile' : '/login')}
              sx={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 0.5,
                cursor: 'pointer',
                py: 0.5,
              }}
            >
              <PersonOutline sx={{ fontSize: 24, color: '#717171' }} />
              <Typography sx={{ fontSize: '10px', fontWeight: 500, color: '#717171' }}>
                {isAuthenticated ? 'Profile' : 'Log in'}
              </Typography>
            </Box>
          </Box>
        </Paper>
      )}
    </LocalizationProvider>
  );
};

export default Hero;
