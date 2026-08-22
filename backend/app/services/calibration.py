def solve_linear(matrix: list[list[float]], vector: list[float]) -> list[float]:
    size = len(vector)
    augmented = [matrix[row][:] + [vector[row]] for row in range(size)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            raise ValueError("control points do not define a stable homography")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            augmented[row] = [current - factor * base for current, base in zip(augmented[row], augmented[column])]
    return [augmented[row][-1] for row in range(size)]


def calculate_homography(control_points: list[dict]) -> list[float]:
    if len(control_points) < 4:
        raise ValueError("at least four pixel/location pairs are required")
    # Four exact points are enough for V2; production calibration should use robust least squares/RANSAC.
    matrix: list[list[float]] = []
    vector: list[float] = []
    for point in control_points[:4]:
        x, y = map(float, point["pixel"])
        longitude, latitude = map(float, point["location"])
        matrix.append([x, y, 1, 0, 0, 0, -longitude * x, -longitude * y])
        vector.append(longitude)
        matrix.append([0, 0, 0, x, y, 1, -latitude * x, -latitude * y])
        vector.append(latitude)
    return solve_linear(matrix, vector) + [1.0]


def project(homography: list[float], x: float, y: float) -> tuple[float, float]:
    denominator = homography[6] * x + homography[7] * y + homography[8]
    if abs(denominator) < 1e-12:
        raise ValueError("point projects to infinity")
    longitude = (homography[0] * x + homography[1] * y + homography[2]) / denominator
    latitude = (homography[3] * x + homography[4] * y + homography[5]) / denominator
    return latitude, longitude
