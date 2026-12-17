# Staff Phone Booking API

Endpoint: `POST /api/orders/phone-booking/`

Authentication: required. Only authorized hotel staff may create phone bookings, and every selected hotel must be within the staff member's assigned scope.

## Existing guest account

```json
{
  "guest_user_id": 123,
  "rooms": [
    {
      "hotel_id": 7,
      "room_type_category": "standard",
      "check_in_date": "2030-05-10",
      "check_out_date": "2030-05-12",
      "guests_count": 1
    }
  ],
  "primary_guest": {
    "full_name": "Guest Name",
    "email": "guest@example.com",
    "phone": "+967700000000"
  }
}
```

## New phone guest profile

For a caller without an account, omit `guest_user_id` and explicitly set `create_guest_account` to `true`. The system creates a guest profile with a generated non-identifying username and an unusable password. This profile cannot authenticate until a separate, verified account-claim or password-enrollment process is implemented.

```json
{
  "create_guest_account": true,
  "rooms": [
    {
      "hotel_id": 7,
      "room_type_category": "standard",
      "check_in_date": "2030-05-10",
      "check_out_date": "2030-05-12",
      "guests_count": 1
    }
  ],
  "primary_guest": {
    "full_name": "Guest Name",
    "email": "guest@example.com",
    "phone": "+967700000000"
  }
}
```

## Controls

- Staff role and hotel access are checked server-side.
- Existing guest IDs must identify an active guest account.
- Existing guest selection and new-profile creation cannot be requested together.
- Name, email, and phone lengths are validated; non-empty email addresses are validated.
- The booking is owned by the guest profile; the authenticated staff member remains the actor for service charges and audit events.
- New profiles have no usable password and are not marked as email-verified.
- Room availability is rechecked during transactional creation while candidate room rows are locked.
- Payment remains pending unless a separately configured payment gateway completes a verified payment flow.

A new phone guest profile is an internal reservation identity, not a verified customer login. Account claiming, identity verification, and credential enrollment are intentionally outside this endpoint.
