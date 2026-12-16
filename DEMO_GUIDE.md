# HCL Trainer Demonstration – Project 3

## Demo sequence

### 1. Problem statement
An online learning team needs to understand course popularity, learner progress, completion rates, and feedback.

### 2. Input
Show `data/learning_data.json` and explain the `courses`, `learners`, `enrollments`, and `feedback` collections.

### 3. Run
```powershell
python main.py
```

### 4. Explain validation
Open `output/processing.log`. Point out the rejected out-of-range progress, unknown learner, duplicate learner-course enrolment, invalid date, and invalid feedback rating.

### 5. Explain analytics
Open:
- `output/course_summary.csv`
- `output/learner_summary.csv`
- `output/monthly_trend.csv`
- `output/analysis_report.json`

### 6. Demonstrate filtering
```powershell
python main.py --category "Programming"
python main.py --search "data"
python main.py --min-enrollments 3
```

### 7. Demonstrate testing
```powershell
python -m unittest discover -s tests -v
```

## Questions to prepare for

**What is Pandas?**  
Pandas is a Python library for tabular data analysis. It provides DataFrames and operations such as grouping, aggregation, merging, and filtering.

**What is JSON?**  
JSON is a lightweight text format for storing structured data as objects and arrays. Python's `json` module parses it into dictionaries and lists.

**Why use regular expressions?**  
A regular expression checks whether an email-like field follows an expected pattern.

**What is groupby?**  
`groupby` splits records into groups based on a key, such as `course_id`, so aggregate calculations can be performed for each group.

**How is completion rate calculated?**  
Count enrolments with progress equal to 100, divide by all valid enrolments for that course, and multiply by 100.

**Why use logging?**  
Logging creates a record of processing events and invalid records, making errors easier to investigate.

**What is the difference between map and filter?**  
`map` transforms each item; `filter` keeps only items that satisfy a condition.

**Why use unit tests?**  
Unit tests verify individual calculations and validation rules so changes do not silently break expected behavior.

**Why are invalid rows rejected?**  
Invalid or inconsistent records can distort analytics. Rejecting and logging them protects the accuracy of the reports.
