/**
 * Staff Scheduling page - departments, positions and shifts.
 * Managers/admins schedule shifts; staff can view and check in/out of their own.
 */

import { useCallback, useEffect, useState } from 'react';
import {
  Box, Button, Chip, Container, FormControl, Grid, InputLabel, MenuItem,
  Paper, Select, Tab, Tabs, TextField, Typography,
} from '@mui/material';
import { Refresh as RefreshIcon } from '@mui/icons-material';
import staffService from '../../services/staffService';
import hotelService from '../../services/hotelService';
import authService from '../../services/authService';
import { useAuth } from '../../context/AuthContext';
import { useNotification } from '../../hooks/useNotification';

const StaffSchedulingPage = () => {
  const { user } = useAuth();
  const { showSuccess, showError } = useNotification();
  const isManager = ['manager', 'admin'].includes(user?.role);

  const [tab, setTab] = useState(0);
  const [loading, setLoading] = useState(false);
  const [shifts, setShifts] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [positions, setPositions] = useState([]);
  const [hotels, setHotels] = useState([]);
  const [users, setUsers] = useState([]);

  const [shiftForm, setShiftForm] = useState({
    hotel: '', staff: '', department: '', position: '',
    shift_date: '', start_time: '09:00', end_time: '17:00', notes: '',
  });
  const [departmentForm, setDepartmentForm] = useState({ hotel: '', name: '', description: '' });
  const [positionForm, setPositionForm] = useState({
    hotel: '', department: '', title: '', description: '', level: 'staff',
  });

  const loadShifts = useCallback(async () => {
    setLoading(true);
    const result = await staffService.getShifts();
    if (result.success) setShifts(result.data || []);
    else showError(typeof result.error === 'string' ? result.error : 'Failed to load shifts');
    setLoading(false);
  }, [showError]);

  const loadOrgData = useCallback(async () => {
    if (!isManager) return;
    const [deptResult, posResult] = await Promise.all([
      staffService.getDepartments(),
      staffService.getPositions(),
    ]);
    if (deptResult.success) setDepartments(deptResult.data || []);
    if (posResult.success) setPositions(posResult.data || []);
  }, [isManager]);

  useEffect(() => {
    loadShifts();
    loadOrgData();
    if (isManager) {
      hotelService.getAll().then((result) => {
        if (result.success) setHotels(result.data.results || result.data || []);
      });
      authService.getUsers().then((result) => {
        if (result.success) {
          const list = result.data.results || result.data || [];
          setUsers(list.filter((u) => ['staff', 'manager', 'admin'].includes(u.role)));
        }
      });
    }
  }, [isManager, loadShifts, loadOrgData]);

  const handleCreateShift = async (event) => {
    event.preventDefault();
    const payload = {
      hotel: Number(shiftForm.hotel),
      staff: Number(shiftForm.staff),
      shift_date: shiftForm.shift_date,
      start_time: shiftForm.start_time,
      end_time: shiftForm.end_time,
      notes: shiftForm.notes,
    };
    if (shiftForm.department) payload.department = Number(shiftForm.department);
    if (shiftForm.position) payload.position = Number(shiftForm.position);
    const result = await staffService.createShift(payload);
    if (result.success) {
      showSuccess('Shift scheduled');
      setShiftForm({
        hotel: '', staff: '', department: '', position: '',
        shift_date: '', start_time: '09:00', end_time: '17:00', notes: '',
      });
      loadShifts();
    } else {
      showError(typeof result.error === 'string' ? result.error : JSON.stringify(result.error));
    }
  };

  const handleShiftAction = async (shift, action) => {
    let result;
    if (action === 'check_in') result = await staffService.checkIn(shift.id);
    else if (action === 'check_out') result = await staffService.checkOut(shift.id);
    else result = await staffService.updateShiftStatus(shift.id, action);
    if (result.success) {
      showSuccess(`Shift updated: ${action}`);
      loadShifts();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Shift update failed');
    }
  };

  const handleCreateDepartment = async (event) => {
    event.preventDefault();
    const result = await staffService.createDepartment({
      hotel: Number(departmentForm.hotel),
      name: departmentForm.name,
      description: departmentForm.description,
    });
    if (result.success) {
      showSuccess('Department created');
      setDepartmentForm({ hotel: '', name: '', description: '' });
      loadOrgData();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Could not create department');
    }
  };

  const handleCreatePosition = async (event) => {
    event.preventDefault();
    const payload = {
      hotel: Number(positionForm.hotel),
      title: positionForm.title,
      description: positionForm.description,
      level: positionForm.level,
    };
    if (positionForm.department) payload.department = Number(positionForm.department);
    const result = await staffService.createPosition(payload);
    if (result.success) {
      showSuccess('Position created');
      setPositionForm({ hotel: '', department: '', title: '', description: '', level: 'staff' });
      loadOrgData();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Could not create position');
    }
  };

  const handleDeleteShift = async (id) => {
    const result = await staffService.deleteShift(id);
    if (result.success) {
      showSuccess('Shift deleted');
      loadShifts();
    } else {
      showError('Could not delete shift');
    }
  };

  return (
    <Container maxWidth="xl" sx={{ py: 3 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 2 }}>
        <Box>
          <Typography variant="h5" fontWeight={700}>Staff Scheduling</Typography>
          <Typography variant="body2" color="text.secondary">
            Departments, positions and shift rota with check-in / check-out tracking.
          </Typography>
        </Box>
        <Button startIcon={<RefreshIcon />} onClick={() => { loadShifts(); loadOrgData(); }} disabled={loading}>
          Refresh
        </Button>
      </Box>

      <Paper sx={{ p: 2, mb: 2 }}>
        <Tabs value={tab} onChange={(_, value) => setTab(value)}>
          <Tab label="Shifts" />
          {isManager && <Tab label="Departments" />}
          {isManager && <Tab label="Positions" />}
        </Tabs>
      </Paper>

      {tab === 0 && (
        <Grid container spacing={2}>
          {isManager && (
            <Grid item xs={12} md={4}>
              <Paper component="form" onSubmit={handleCreateShift} sx={{ p: 2 }}>
                <Typography variant="h6" gutterBottom>Schedule Shift</Typography>
                <Grid container spacing={2}>
                  <Grid item xs={12}>
                    <FormControl fullWidth size="small" required>
                      <InputLabel>Hotel</InputLabel>
                      <Select
                        value={shiftForm.hotel} label="Hotel"
                        onChange={(e) => setShiftForm({ ...shiftForm, hotel: e.target.value })}
                      >
                        <MenuItem value="" disabled>Select hotel</MenuItem>
                        {hotels.map((hotel) => (
                          <MenuItem key={hotel.id} value={hotel.id}>{hotel.name}</MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                  </Grid>
                  <Grid item xs={12}>
                    <FormControl fullWidth size="small" required>
                      <InputLabel>Staff Member</InputLabel>
                      <Select
                        value={shiftForm.staff} label="Staff Member"
                        onChange={(e) => setShiftForm({ ...shiftForm, staff: e.target.value })}
                      >
                        <MenuItem value="" disabled>Select staff member</MenuItem>
                        {users.map((staff) => (
                          <MenuItem key={staff.id} value={staff.id}>
                            {staff.username} ({staff.role})
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                  </Grid>
                  <Grid item xs={12}>
                    <TextField
                      required fullWidth size="small" type="date" label="Shift Date"
                      InputLabelProps={{ shrink: true }}
                      value={shiftForm.shift_date}
                      onChange={(e) => setShiftForm({ ...shiftForm, shift_date: e.target.value })}
                    />
                  </Grid>
                  <Grid item xs={6}>
                    <TextField
                      required fullWidth size="small" type="time" label="Start"
                      InputLabelProps={{ shrink: true }}
                      value={shiftForm.start_time}
                      onChange={(e) => setShiftForm({ ...shiftForm, start_time: e.target.value })}
                    />
                  </Grid>
                  <Grid item xs={6}>
                    <TextField
                      required fullWidth size="small" type="time" label="End"
                      InputLabelProps={{ shrink: true }}
                      value={shiftForm.end_time}
                      onChange={(e) => setShiftForm({ ...shiftForm, end_time: e.target.value })}
                    />
                  </Grid>
                  <Grid item xs={12}>
                    <FormControl fullWidth size="small">
                      <InputLabel>Department (optional)</InputLabel>
                      <Select
                        value={shiftForm.department} label="Department (optional)"
                        onChange={(e) => setShiftForm({ ...shiftForm, department: e.target.value })}
                      >
                        <MenuItem value="">None</MenuItem>
                        {departments
                          .filter((d) => !shiftForm.hotel || String(d.hotel) === String(shiftForm.hotel))
                          .map((department) => (
                            <MenuItem key={department.id} value={department.id}>{department.name}</MenuItem>
                          ))}
                      </Select>
                    </FormControl>
                  </Grid>
                  <Grid item xs={12}>
                    <FormControl fullWidth size="small">
                      <InputLabel>Position (optional)</InputLabel>
                      <Select
                        value={shiftForm.position} label="Position (optional)"
                        onChange={(e) => setShiftForm({ ...shiftForm, position: e.target.value })}
                      >
                        <MenuItem value="">None</MenuItem>
                        {positions
                          .filter((p) => !shiftForm.hotel || String(p.hotel) === String(shiftForm.hotel))
                          .map((position) => (
                            <MenuItem key={position.id} value={position.id}>{position.title}</MenuItem>
                          ))}
                      </Select>
                    </FormControl>
                  </Grid>
                  <Grid item xs={12}>
                    <TextField
                      fullWidth size="small" label="Notes"
                      value={shiftForm.notes}
                      onChange={(e) => setShiftForm({ ...shiftForm, notes: e.target.value })}
                    />
                  </Grid>
                  <Grid item xs={12}>
                    <Button type="submit" variant="contained">Schedule Shift</Button>
                  </Grid>
                </Grid>
              </Paper>
            </Grid>
          )}

          <Grid item xs={12} md={isManager ? 8 : 12}>
            <Paper sx={{ p: 2 }}>
              <Typography variant="h6" gutterBottom>Shifts</Typography>
              {shifts.length === 0 ? (
                <Typography color="text.secondary">No shifts found.</Typography>
              ) : shifts.map((shift) => (
                <Box key={shift.id} sx={{ py: 1.5, borderBottom: '1px solid #eee' }}>
                  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' }}>
                    <Typography fontWeight={600}>
                      {shift.staff_name} · {shift.shift_date}
                    </Typography>
                    <Chip size="small" label={shift.status} color={shift.status === 'checked_in' ? 'success' : 'default'} />
                    <Typography variant="body2">
                      {shift.start_time}–{shift.end_time}
                    </Typography>
                    <Typography variant="caption" color="text.secondary">
                      {shift.department_name || 'No department'}
                      {shift.position_title ? ` · ${shift.position_title}` : ''}
                    </Typography>
                  </Box>
                  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mt: 1 }}>
                    {shift.status === 'scheduled' && Number(shift.staff) === Number(user?.id) && (
                      <Button size="small" variant="contained" onClick={() => handleShiftAction(shift, 'check_in')}>
                        Check In
                      </Button>
                    )}
                    {shift.status === 'checked_in' && Number(shift.staff) === Number(user?.id) && (
                      <Button size="small" variant="contained" onClick={() => handleShiftAction(shift, 'check_out')}>
                        Check Out
                      </Button>
                    )}
                    {isManager && shift.status === 'scheduled' && (
                      <>
                        <Button size="small" variant="outlined" onClick={() => handleShiftAction(shift, 'absent')}>
                          Mark Absent
                        </Button>
                        <Button size="small" color="error" onClick={() => handleShiftAction(shift, 'cancelled')}>
                          Cancel
                        </Button>
                      </>
                    )}
                    {isManager && ['scheduled', 'cancelled'].includes(shift.status) && (
                      <Button size="small" color="error" onClick={() => handleDeleteShift(shift.id)}>
                        Delete
                      </Button>
                    )}
                  </Box>
                </Box>
              ))}
            </Paper>
          </Grid>
        </Grid>
      )}

      {tab === 1 && isManager && (
        <Grid container spacing={2}>
          <Grid item xs={12} md={5}>
            <Paper component="form" onSubmit={handleCreateDepartment} sx={{ p: 2 }}>
              <Typography variant="h6" gutterBottom>New Department</Typography>
              <Grid container spacing={2}>
                <Grid item xs={12}>
                  <FormControl fullWidth size="small" required>
                    <InputLabel>Hotel</InputLabel>
                    <Select
                      value={departmentForm.hotel} label="Hotel"
                      onChange={(e) => setDepartmentForm({ ...departmentForm, hotel: e.target.value })}
                    >
                      <MenuItem value="" disabled>Select hotel</MenuItem>
                      {hotels.map((hotel) => (
                        <MenuItem key={hotel.id} value={hotel.id}>{hotel.name}</MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12}>
                  <TextField
                    required fullWidth size="small" label="Name"
                    value={departmentForm.name}
                    onChange={(e) => setDepartmentForm({ ...departmentForm, name: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12}>
                  <TextField
                    fullWidth size="small" label="Description"
                    value={departmentForm.description}
                    onChange={(e) => setDepartmentForm({ ...departmentForm, description: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12}>
                  <Button type="submit" variant="contained">Create Department</Button>
                </Grid>
              </Grid>
            </Paper>
          </Grid>
          <Grid item xs={12} md={7}>
            <Paper sx={{ p: 2 }}>
              <Typography variant="h6" gutterBottom>Departments</Typography>
              {departments.map((department) => (
                <Box key={department.id} sx={{ py: 1, borderBottom: '1px solid #eee' }}>
                  <Typography fontWeight={600}>{department.name}</Typography>
                  <Typography variant="body2" color="text.secondary">{department.description || '—'}</Typography>
                </Box>
              ))}
            </Paper>
          </Grid>
        </Grid>
      )}

      {tab === 2 && isManager && (
        <Grid container spacing={2}>
          <Grid item xs={12} md={5}>
            <Paper component="form" onSubmit={handleCreatePosition} sx={{ p: 2 }}>
              <Typography variant="h6" gutterBottom>New Position</Typography>
              <Grid container spacing={2}>
                <Grid item xs={12}>
                  <FormControl fullWidth size="small" required>
                    <InputLabel>Hotel</InputLabel>
                    <Select
                      value={positionForm.hotel} label="Hotel"
                      onChange={(e) => setPositionForm({ ...positionForm, hotel: e.target.value })}
                    >
                      <MenuItem value="" disabled>Select hotel</MenuItem>
                      {hotels.map((hotel) => (
                        <MenuItem key={hotel.id} value={hotel.id}>{hotel.name}</MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12}>
                  <TextField
                    required fullWidth size="small" label="Title"
                    value={positionForm.title}
                    onChange={(e) => setPositionForm({ ...positionForm, title: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12}>
                  <FormControl fullWidth size="small">
                    <InputLabel>Level</InputLabel>
                    <Select
                      value={positionForm.level} label="Level"
                      onChange={(e) => setPositionForm({ ...positionForm, level: e.target.value })}
                    >
                      <MenuItem value="staff">Staff</MenuItem>
                      <MenuItem value="supervisor">Supervisor</MenuItem>
                      <MenuItem value="manager">Manager</MenuItem>
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12}>
                  <TextField
                    fullWidth size="small" label="Description"
                    value={positionForm.description}
                    onChange={(e) => setPositionForm({ ...positionForm, description: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12}>
                  <Button type="submit" variant="contained">Create Position</Button>
                </Grid>
              </Grid>
            </Paper>
          </Grid>
          <Grid item xs={12} md={7}>
            <Paper sx={{ p: 2 }}>
              <Typography variant="h6" gutterBottom>Positions</Typography>
              {positions.map((position) => (
                <Box key={position.id} sx={{ py: 1, borderBottom: '1px solid #eee' }}>
                  <Typography fontWeight={600}>{position.title}</Typography>
                  <Typography variant="body2" color="text.secondary">
                    {position.department_name || 'No department'} · {position.level}
                  </Typography>
                </Box>
              ))}
            </Paper>
          </Grid>
        </Grid>
      )}
    </Container>
  );
};

export default StaffSchedulingPage;
