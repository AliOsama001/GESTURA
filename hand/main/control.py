import config


def clamp_speed(value):
    if value > 100:
        return 100
    if value < -100:
        return -100
    return value


def lround(value):
    """Round half away from zero, like C lroundf()."""
    if value >= 0:
        return int(value + 0.5)
    return -int(-value + 0.5)


def angle_to_speed(angle_deg, linear_blend=1.0):
    """Map tilt angle in degrees to motor speed (-100..100).

    0 inside ANGLE_DEADZONE_DEG, then blended linear/quadratic up to +/-100
    at MAX_TILT_DEG. Lower linear_blend gives gentler small-angle response.
    """
    a = angle_deg
    if a > 90.0:
        a = 90.0
    if a < -90.0:
        a = -90.0

    magnitude = abs(a)
    if magnitude <= config.ANGLE_DEADZONE_DEG:
        return 0

    span = config.MAX_TILT_DEG - config.ANGLE_DEADZONE_DEG
    if span <= 0.0:
        return lround(-100.0 if a < 0.0 else 100.0)

    t = (magnitude - config.ANGLE_DEADZONE_DEG) / span
    if t > 1.0:
        t = 1.0

    curved = linear_blend * t + (1.0 - linear_blend) * (t * t)
    speed = curved * 100.0
    return lround(-speed if a < 0.0 else speed)


def map_axes(pitch_deg, roll_deg):
    """Apply SWAP_AXES, PITCH_SIGN, and ROLL_SIGN to raw MPU angles."""
    if config.SWAP_AXES:
        fb_raw = roll_deg
        lr_raw = pitch_deg
    else:
        fb_raw = pitch_deg
        lr_raw = roll_deg

    return (config.PITCH_SIGN * fb_raw, config.ROLL_SIGN * lr_raw)


def mix_differential(throttle, steer):
    """Mix throttle and steer (-100..100) into clamped (left, right)."""
    left = clamp_speed(throttle + steer)
    right = clamp_speed(throttle - steer)
    return (left, right)


def compute_speeds(pitch_deg, roll_deg):
    """Convert pitch and roll angles into target (left, right, throttle, steer)."""
    fb_deg, lr_deg = map_axes(pitch_deg, roll_deg)
    throttle = angle_to_speed(fb_deg, config.THROTTLE_CURVE_BLEND)
    steer = angle_to_speed(lr_deg, config.STEER_CURVE_BLEND)
    left, right = mix_differential(throttle, steer)
    return (left, right, throttle, steer)


def _step_toward(current, target, ramp_up, ramp_down):
    """Move current toward target by at most ramp_up (away) or ramp_down (to 0)."""
    if target == current:
        return current

    if (current > 0 and target < current) or (current < 0 and target > current):
        step = ramp_down
        if current > 0 and target < 0:
            nxt = current - step
            return 0 if nxt < 0 else nxt
        if current < 0 and target > 0:
            nxt = current + step
            return 0 if nxt > 0 else nxt
    else:
        step = ramp_up

    if target > current:
        nxt = current + step
        return target if nxt > target else nxt
    nxt = current - step
    return target if nxt < target else nxt


class DriveShaper:
    """Applies progressive curve + slew-rate ramping every control tick."""

    def __init__(self):
        self.throttle = 0
        self.steer = 0

    def reset(self):
        self.throttle = 0
        self.steer = 0

    def update(self, pitch_deg, roll_deg):
        """Return ramped (left, right, throttle, steer) for one tick."""
        _, _, target_throttle, target_steer = compute_speeds(
            pitch_deg, roll_deg)

        self.throttle = _step_toward(
            self.throttle,
            target_throttle,
            config.THROTTLE_RAMP_UP,
            config.THROTTLE_RAMP_DOWN,
        )
        self.steer = _step_toward(
            self.steer,
            target_steer,
            config.STEER_RAMP_UP,
            config.STEER_RAMP_DOWN,
        )

        left, right = mix_differential(self.throttle, self.steer)
        return (left, right, self.throttle, self.steer)


def direction_label(throttle, steer):
    """Human-readable direction name from throttle and steer speeds."""
    if throttle == 0 and steer == 0:
        return "FLAT (STOP)"

    parts = []
    if throttle > 0:
        parts.append("FORWARD")
    elif throttle < 0:
        parts.append("BACKWARD")

    if steer > 0:
        parts.append("RIGHT")
    elif steer < 0:
        parts.append("LEFT")

    return "+".join(parts)
