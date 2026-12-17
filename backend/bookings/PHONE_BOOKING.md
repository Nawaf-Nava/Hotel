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

## Existing guest lookup

Staff can search existing guest accounts before creating a new phone guest:

`GET /api/orders/guest-search/?hotel=7&q=search-term`

- Requires an authenticated staff, manager, or administrator account.
- Requires at least 3 characters.
- Searches name, username, email, phone, and previously recorded booking-guest contact details.
- Returns at most 10 active guest accounts.
- Results are restricted to guests with booking history at the explicitly selected hotel, and that hotel must be within the requesting staff member's access scope.
- The response includes the guest account ID and contact fields needed to confirm the selection in the phone-booking form.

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

## Check-out charges and amount due

Additional charges recorded during check-out are validated as non-negative monetary values with at most two decimal places. They are stored separately from the original booking total and included in the final invoice and payment balance. The payable amount includes the discounted booking total, separately recorded check-out charges, and post-booking add-ons (staff-added services, restaurant orders, and service requests). Services selected during the original booking are already included in the booking total and are not counted twice.

## Controls

- Staff role and hotel access are checked server-side.
- Existing guest IDs must identify an active guest account with booking history at one of the selected hotels.
- Existing guest selection and new-profile creation cannot be requested together.
- Name, email, and phone lengths are validated; non-empty email addresses are validated.
- The booking is owned by the guest profile; the authenticated staff member remains the actor for service charges and audit events.
- New profiles have no usable password and are not marked as email-verified.
- Room availability is rechecked during transactional creation while candidate room rows are locked.
- Payment remains pending unless a separately configured payment gateway completes a verified payment flow.

A new phone guest profile is an internal reservation identity, not a verified customer login. Account claiming, identity verification, and credential enrollment are intentionally outside this endpoint.
