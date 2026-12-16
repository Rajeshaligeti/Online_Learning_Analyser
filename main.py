"""Command-line interface for the Online Learning Platform Data Analyzer."""
import argparse
from pathlib import Path

from analyzer import filter_courses, run_pipeline


def parse_args():
    parser = argparse.ArgumentParser(
        description="Analyze course popularity, learner progress, and course feedback."
    )
    parser.add_argument("--input", type=Path, default=Path("data/learning_data.json"))
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--category", help="Filter displayed courses by category.")
    parser.add_argument("--min-enrollments", type=int, default=0,
                        help="Show courses with at least this many enrollments.")
    parser.add_argument("--search", help="Search course names (case-insensitive).")
    return parser.parse_args()


def main():
    args = parse_args()
    if args.min_enrollments < 0:
        raise SystemExit("--min-enrollments cannot be negative.")

    try:
        report = run_pipeline(args.input, args.output)
    except (FileNotFoundError, ValueError) as error:
        raise SystemExit(f"ERROR: {error}") from error

    print("\n========== ONLINE LEARNING PLATFORM ANALYTICS ==========")
    print(f"Courses                  : {report['total_courses']}")
    print(f"Learners                 : {report['total_learners']}")
    print(f"Valid enrollments        : {report['valid_enrollments']}")
    print(f"Completed enrollments    : {report['completed_enrollments']}")
    print(f"Overall completion rate  : {report['overall_completion_rate_pct']}%")
    print(f"Valid feedback records   : {report['valid_feedback_records']}")
    print(f"Average platform rating  : {report['average_platform_rating']}/5")
    print(f"Most popular course      : {report['most_popular_course'] or 'N/A'}")

    # filter() is used to select courses meeting the command-line conditions.
    ranked = report["course_rankings"]
    filtered = list(filter(
        lambda course: course["enrollments"] >= args.min_enrollments
        and (not args.category or course["category"].casefold() == args.category.casefold())
        and (not args.search or args.search.casefold() in course["course_name"].casefold()),
        ranked,
    ))

    print("\nCourse rankings:")
    # map() formats each selected course into a presentation string.
    lines = map(
        lambda course: (
            f"{course['popularity_rank']}. {course['course_name']} "
            f"| Enrollments: {course['enrollments']} "
            f"| Completion: {course['completion_rate_pct']}% "
            f"| Avg rating: {course['average_rating']}/5"
        ),
        filtered,
    )
    for line in lines:
        print(line)

    print(f"\nOutput directory: {args.output.resolve()}")


if __name__ == "__main__":
    main()
